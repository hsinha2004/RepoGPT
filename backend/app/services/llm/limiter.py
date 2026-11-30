from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from redis.asyncio import Redis

logger = structlog.get_logger(__name__)


# One semaphore per (provider, event loop): providers are built per request, so a per-instance
# semaphore would never actually limit concurrency.
_SEMAPHORES: dict[tuple[str, int, int], asyncio.Semaphore] = {}


def _shared_semaphore(provider: str, max_concurrency: int) -> asyncio.Semaphore:
    loop_id = id(asyncio.get_running_loop())
    key = (provider, max_concurrency, loop_id)
    if key not in _SEMAPHORES:
        _SEMAPHORES[key] = asyncio.Semaphore(max_concurrency)
    return _SEMAPHORES[key]


class LLMLimiter:
    """Manages shared concurrency and rate limits (RPM) across LLM calls (§7.6, §9.7)."""

    def __init__(
        self,
        provider: str,
        max_rpm: int = 10,
        max_concurrency: int = 4,
        redis_client: Redis | None = None,
    ) -> None:
        self.provider = provider
        self.max_rpm = max_rpm
        self.max_concurrency = max_concurrency
        self.redis_client = redis_client

    def _redis(self) -> Redis | None:
        """Explicit client, else the process-wide one when it has been initialised."""
        if self.redis_client is not None:
            return self.redis_client
        try:
            from app.db.redis import get_redis

            return get_redis()
        except Exception:
            return None

    @asynccontextmanager
    async def acquire(self):
        """Acquires a concurrency slot and respects RPM limits via bounded wait."""
        # 1. Concurrency limit, shared by every provider instance in this event loop
        async with _shared_semaphore(self.provider, self.max_concurrency):
            # 2. RPM sliding window limiter, shared across processes through Redis
            if self.max_rpm > 0:
                await self._wait_for_rpm_slot()
            yield

    async def _wait_for_rpm_slot(self) -> None:
        """Checks Redis for RPM limit and waits if needed (bounded)."""
        client = self._redis()
        if client is None:
            return

        key = f"llm:rpm:{self.provider}"
        now = time.time()
        window_start = now - 60.0
        max_wait_seconds = 60.0
        start_wait = time.time()

        while time.time() - start_wait < max_wait_seconds:
            try:
                # Remove timestamps older than 60s
                pipe = client.pipeline()
                pipe.zremrangebyscore(key, 0, window_start)
                pipe.zcard(key)
                results = await pipe.execute()
                count = results[1]

                if count < self.max_rpm:
                    # Slot available: add timestamp and set TTL
                    now_ms = time.time()
                    pipe2 = client.pipeline()
                    pipe2.zadd(key, {str(now_ms): now_ms})
                    pipe2.expire(key, 65)
                    await pipe2.execute()
                    return

                # Limit reached: wait short interval
                await asyncio.sleep(1.0)
                now = time.time()
                window_start = now - 60.0
            except Exception as e:
                logger.warning("llm_limiter_redis_error", error=str(e))
                # On redis failure, fail-open to avoid stalling
                return

        logger.warning("llm_limiter_timeout_exceeded", provider=self.provider)
