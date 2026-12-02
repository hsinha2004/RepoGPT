"""SDK clients opened by LLM providers, so a worker task can close them before its loop ends.

A Celery task runs in its own ``asyncio.run`` loop. An SDK client garbage-collected after that
loop has closed tries to close its connection pool on a dead loop ("Event loop is closed").
"""

import weakref
from typing import Any

_open: "weakref.WeakSet[Any]" = weakref.WeakSet()


def track(client: Any) -> Any:
    """Remember an SDK client that has an async ``close()``; returns it unchanged."""
    _open.add(client)
    return client


def snapshot() -> set[int]:
    """Identities of the clients open right now."""
    return {id(c) for c in _open}


async def close_opened_since(before: set[int]) -> None:
    """Close the clients opened after ``before`` was taken; earlier ones stay in use."""
    for client in list(_open):
        if id(client) in before:
            continue
        try:
            await client.close()
        except Exception:
            pass
        _open.discard(client)
