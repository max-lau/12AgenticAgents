"""Unit tests for Sam — The First Responder."""

import asyncio
from datetime import datetime, timezone

from agents.sam import SamAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import PortClosureV1


def test_sam_idempotency_declares_crisis_once() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        sam = SamAgent(bus=bus)
        await vera.start()
        await sam.start()

        payload = PortClosureV1(
            port_code="USLAX",
            closure_reason="Labor strike",
            estimated_duration_hours=72,
            authority_reference="PA-ONE",
            announced_at=datetime.now(timezone.utc),
        )
        event = EventEnvelope(
            event_type="raw.port.closure.v1",
            producer="test",
            correlation_id="incident-one",
            payload=payload.model_dump(),
        )
        await bus.publish(event)
        await bus.publish(event.model_copy(update={"event_id": "dup-1"}))
        await bus.publish(event.model_copy(update={"event_id": "dup-2"}))

        crises = await bus.replay(event_type="crisis.declared.v1")
        assert len(crises) == 1
        assert crises[0].payload["severity"] == "tier_1"
        assert sam.stats()["duplicates_dropped"] == 2

    asyncio.run(_run())
