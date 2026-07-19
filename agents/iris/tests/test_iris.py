"""Unit tests for Iris — The Watchtower."""

import asyncio

from agents.iris import IrisAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.observability.tracer import Tracer


def test_iris_traces_all_subscribed_events() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-test")
        iris = IrisAgent(bus=bus, tracer=tracer)
        await iris.start()

        await bus.publish(
            EventEnvelope(
                event_type="crisis.declared.v1",
                producer="test",
                correlation_id="c1",
                payload={"incident_id": "i1"},
            )
        )

        dashboard = iris.dashboard()
        assert dashboard["total_events_on_bus"] == 1
        assert dashboard["trace_summary"]["total_events"] == 1

    asyncio.run(_run())
