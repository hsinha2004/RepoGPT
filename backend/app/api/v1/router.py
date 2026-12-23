"""
API v1 root router aggregator.
"""

from fastapi import APIRouter, Depends

from app.api.v1 import (
    admin,
    auth,
    conversations,
    health,
    insights,
    jobs,
    messages,
    repos,
    reviews,
    users,
    webhooks,
)
from app.core.config import get_settings
from app.core.rate_limit import rate_limit

api_v1_router = APIRouter(prefix="/api/v1")

# Per-IP limit for every user-facing route (health probes and GitHub webhooks are exempt).
ip_limit = [Depends(rate_limit(lambda _: get_settings().RATE_LIMIT_PER_MINUTE, scope="ip"))]

# Mount routes
api_v1_router.include_router(health.router)
api_v1_router.include_router(webhooks.router)
for module in (auth, users, repos, insights, jobs, conversations, messages, admin, reviews):
    api_v1_router.include_router(module.router, dependencies=ip_limit)
