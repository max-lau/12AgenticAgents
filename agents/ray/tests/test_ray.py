"""Unit tests for Ray — The Detective."""

import asyncio
from datetime import datetime, timezone

from agents.ray import RayAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisDeclaredV1


def test_ray_detects_fraud_in_react_loop() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        ray = RayAgent(bus=bus)
        await vera.start()
        await ray.start()

        crisis = CrisisDeclaredV1(
            incident_id="INC-TEST-001",
            severity="tier_1",
            port_code="USLAX",
            estimated_duration_hours=72,
            affected_shipment_count=1800,
            declared_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.declared.v1",
                producer="test",
                correlation_id="thread-fraud",
                payload=crisis.model_dump(),
            )
        )

        fraud_events = await bus.replay(event_type="fraud.suspected.v1")
        assert len(fraud_events) == 1
        payload = fraud_events[0].payload
        assert payload["shipment_id"] == "SHP-1001"
        assert payload["confidence"] >= 0.9
        assert ray.stats()["frauds_detected"] == 1

    asyncio.run(_run())
