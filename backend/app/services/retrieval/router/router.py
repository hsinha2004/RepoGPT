from __future__ import annotations

from app.schemas.retrieval import RetrievalStrategy, RouterEnrich, RouteResult
from app.services.retrieval.router.heuristic import route_heuristically


def route_query(query: str, strategy: RetrievalStrategy | None = None) -> RouteResult:
    """Intent, strategy, weights and extra searches for a question; ``strategy`` is the user's pick."""
    route = route_heuristically(query)
    if strategy and strategy != "auto":
        route.strategy = strategy
        if strategy in ("keyword", "vector"):
            # Picked on its own to see what this one search finds, so nothing else is mixed in.
            route.enrich = RouterEnrich(symbol_lookup=False)
    return route
