"""Unit tests for Simon — The War Room."""

import asyncio
from datetime import datetime, timezone

from agents.simon import SimonAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import ReroutePlanV1

from conftest import FakeLLMClient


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


def test_simon_uses_llm_client_for_debate_text() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        fake_llm = FakeLLMClient(
            response_text="PITCH: LLM pitch.\nRISK: LLM risk.\nCritique: LLM critique.",
        )
        simon = SimonAgent(bus=bus, llm_client=fake_llm)
        await vera.start()
        await simon.start()

        plan = ReroutePlanV1(
            plan_id="PLAN-002",
            incident_id="INC-002",
            shipments=[{"shipment_id": "SHP-1002"}],
            estimated_cost_usd=20_000,
            estimated_time_hours=3,
            generated_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="reroute.plan.v1",
                producer="test",
                correlation_id="thread-simon-llm",
                payload=plan.model_dump(),
            )
        )

        strategies = await bus.replay(event_type="strategy.recommended.v1")
        assert len(strategies) == 1
        assert fake_llm.calls
        assert "LLM pitch" in strategies[0].payload["recommendation"]

    asyncio.run(_run())
