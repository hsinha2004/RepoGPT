"""Server-Sent Events helpers (§9.8)."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Any

PING = ": ping\n\n"
KEEPALIVE_SECONDS = 15.0

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


async def with_keepalive(
    source: AsyncIterator[str], interval: float = KEEPALIVE_SECONDS
) -> AsyncIterator[str]:
    """Forward SSE chunks from ``source``, sending a comment ping whenever it is quiet.

    Retrieval and LLM retries can be silent for longer than proxies and browsers tolerate;
    the ping keeps the connection open. ``source`` runs in one producer task so that a client
    disconnect cancels it cleanly (the chat stream then saves the partial answer).
    """
    queue: asyncio.Queue[Any] = asyncio.Queue()
    done = object()

    async def produce() -> None:
        try:
            async for chunk in source:
                queue.put_nowait(chunk)
        except Exception as exc:
            queue.put_nowait(exc)
        finally:
            queue.put_nowait(done)

    producer = asyncio.create_task(produce())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=interval)
            except TimeoutError:
                yield PING
                continue
            if item is done:
                break
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        if not producer.done():
            producer.cancel()
            with contextlib.suppress(BaseException):
                await producer
