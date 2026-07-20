"""Unit tests for Simon — The War Room."""

import asyncio
from datetime import datetime, timezone

from agents.simon import SimonAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import ReroutePlanV1


def test_simon_debate_recommends_strategy() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        simon = SimonAgent(bus=bus)
        await vera.start()
        await simon.start()

        plan = ReroutePlanV1(
            plan_id="PLAN-001",
            incident_id="INC-001",
            shipments=[{"shipment_id": "SHP-1001"}],
            estimated_cost_usd=20_000,
            estimated_time_hours=3,
            generated_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="reroute.plan.v1",
                producer="test",
                correlation_id="thread-simon",
                payload=plan.model_dump(),
            )
        )

        strategies = await bus.replay(event_type="strategy.recommended.v1")
        assert len(strategies) == 1
        payload = strategies[0].payload
        assert payload["incident_id"] == "INC-001"
        assert 0.0 <= payload["confidence"] <= 1.0
        assert payload["minority_report"] is not None

    asyncio.run(_run())
