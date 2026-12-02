"""Worker tasks close the AI SDK clients they opened, and only those."""

import pytest

from app.services.llm import clients


class _Client:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_only_clients_opened_during_the_task_are_closed() -> None:
    earlier = clients.track(_Client())
    before = clients.snapshot()
    during = clients.track(_Client())

    await clients.close_opened_since(before)

    assert during.closed
    assert not earlier.closed
