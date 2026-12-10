import asyncio

import pytest
from careerradar.cli import run_scheduler
from careerradar.domain import Trigger


async def test_scheduler_recovers_from_failed_batch_and_preserves_cancellation():
    calls = []

    class Collector:
        async def collect(self, trigger):
            calls.append(trigger)
            if len(calls) == 1:
                raise RuntimeError("Transient collection failure")
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await run_scheduler(Collector(), 0)
    assert calls == [Trigger.SCHEDULED, Trigger.SCHEDULED]
