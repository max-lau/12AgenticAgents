"""Unit tests for Duke — The Conductor."""

import asyncio
from datetime import datetime, timezone

from agents.duke import DukeAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisDeclaredV1


def test_duke_generates_reroute_plan() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        duke = DukeAgent(bus=bus)
        await vera.start()
        await duke.start()

        crisis = CrisisDeclaredV1(
            incident_id="INC-DUKE-001",
            severity="tier_1",
            port_code="USLAX",
            estimated_duration_hours=72,
            affected_shipment_count=3,
            declared_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.declared.v1",
                producer="test",
                correlation_id="thread-duke",
                payload=crisis.model_dump(),
            )
        )

        plans = await bus.replay(event_type="reroute.plan.v1")
        assert len(plans) == 1
        payload = plans[0].payload
        assert payload["incident_id"] == "INC-DUKE-001"
        assert payload["estimated_cost_usd"] > 0
        assert len(payload["shipments"]) == 3

        tools = await bus.replay(event_type="tool.invoked.v1")
        assert len(tools) == 3
        assert duke.stats()["tools_invoked"] == 3

    asyncio.run(_run())
