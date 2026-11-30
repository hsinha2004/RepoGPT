"""SSE keep-alive wrapper (§9.8)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.core.sse import PING, with_keepalive


@pytest.mark.asyncio
async def test_pings_while_the_source_is_silent_then_forwards_chunks() -> None:
    async def slow() -> AsyncIterator[str]:
        await asyncio.sleep(0.12)
        yield "event: token\ndata: {}\n\n"

    out = [chunk async for chunk in with_keepalive(slow(), interval=0.05)]
    assert out[-1].startswith("event: token")
    assert out.count(PING) >= 1


@pytest.mark.asyncio
async def test_closing_the_stream_cancels_the_source() -> None:
    cancelled = asyncio.Event()

    async def endless() -> AsyncIterator[str]:
        try:
            yield "event: status\ndata: {}\n\n"
            await asyncio.sleep(10)
            yield "never"
        except asyncio.CancelledError:
            cancelled.set()
            raise

    stream = with_keepalive(endless(), interval=5)
    assert (await stream.__anext__()).startswith("event: status")
    await stream.aclose()
    assert cancelled.is_set()
