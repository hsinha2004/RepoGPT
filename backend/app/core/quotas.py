"""
Daily per-user quota tracking using Redis counters expiring at 00:00 UTC.
"""

from datetime import UTC, datetime, timedelta

import structlog

from app.core.config import get_settings
from app.core.errors import QuotaExceededError
from app.db.redis import get_redis

logger = structlog.get_logger(__name__)


def get_seconds_until_midnight_utc() -> int:
    """Calculate remaining seconds until 00:00 UTC."""
    now = datetime.now(UTC)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((tomorrow - now).total_seconds())


QUOTA_KINDS = ("questions", "ingestions", "syncs", "reviews", "tokens")


def quota_limit(kind: str) -> int:
    settings = get_settings()
    return {
        "questions": settings.DEFAULT_QUOTA_QUESTIONS_PER_DAY,
        "ingestions": settings.DEFAULT_QUOTA_INGESTIONS_PER_DAY,
        "syncs": settings.DEFAULT_QUOTA_SYNCS_PER_DAY,
        "reviews": settings.DEFAULT_QUOTA_REVIEWS_PER_DAY,
        "tokens": settings.DEFAULT_QUOTA_TOKENS_PER_DAY,
    }.get(kind, 1000)


async def get_quota_usage(user_id: str) -> dict[str, int]:
    """Today's consumed amount per quota kind (0 when Redis is unavailable)."""
    usage = dict.fromkeys(QUOTA_KINDS, 0)
    try:
        redis = get_redis()
        date_str = datetime.now(UTC).strftime("%Y%m%d")
        values = await redis.mget([f"quota:{user_id}:{k}:{date_str}" for k in QUOTA_KINDS])
    except Exception as e:
        logger.warning("quota_usage_unavailable", error=str(e))
        return usage
    for kind, value in zip(QUOTA_KINDS, values, strict=True):
        usage[kind] = int(value or 0)
    return usage


async def ensure_quota_left(user_id: str, kind: str) -> None:
    """Refuse work when today's ``kind`` quota is already used up (tokens are only known
    after an answer, so they are counted afterwards and checked before the next one)."""
    used = (await get_quota_usage(user_id)).get(kind, 0)
    if used >= quota_limit(kind):
        raise QuotaExceededError(
            message=f"Daily {kind} quota used up (Limit: {quota_limit(kind)}). Resets at 00:00 UTC."
        )


async def check_and_consume_quota(
    user_id: str,
    kind: str,
    amount: int = 1,
    limit: int | None = None,
) -> None:
    """
    Check and increment user daily quota in Redis.
    Key format: quota:{user_id}:{kind}:{YYYYMMDD}
    """
    if limit is None:
        limit = quota_limit(kind)

    try:
        redis = get_redis()
    except Exception:
        return

    now_utc = datetime.now(UTC)
    date_str = now_utc.strftime("%Y%m%d")
    key = f"quota:{user_id}:{kind}:{date_str}"

    ttl = get_seconds_until_midnight_utc()
    pipe = redis.pipeline()
    pipe.incrby(key, amount)
    pipe.expire(key, ttl + 60)

    try:
        results = await pipe.execute()
        current_val = results[0]
        if current_val > limit:
            reset_at = (now_utc + timedelta(seconds=ttl)).isoformat()
            logger.warning(
                "quota_exceeded", user_id=user_id, kind=kind, current=current_val, limit=limit
            )
            raise QuotaExceededError(
                message=f"Daily {kind} quota exceeded (Limit: {limit}). Resets at 00:00 UTC.",
                reset_at=reset_at,
            )
    except QuotaExceededError:
        raise
    except Exception as e:
        logger.warning("quota_redis_error", error=str(e))
