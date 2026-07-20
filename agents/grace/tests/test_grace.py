"""Unit tests for Grace — The Diplomat."""

import asyncio
from datetime import datetime, timezone

from agents.grace import GraceAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import FraudSuspectedV1


def test_grace_raises_approval_for_fraud() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        grace = GraceAgent(bus=bus, auto_resolve={"fraud_confirmation": "approved"})
        await vera.start()
        await grace.start()

        fraud = FraudSuspectedV1(
            case_id="CASE-001",
            shipment_id="SHP-1001",
            suspicious_request_id="REQ-001",
            reasoning=[{"iteration": "1", "thought": "Unauthorized requester"}],
            confidence=0.92,
            detected_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="fraud.suspected.v1",
                producer="test",
                correlation_id="thread-grace",
                payload=fraud.model_dump(),
            )
        )

        requested = await bus.replay(event_type="approval.requested.v1")
        resolved = await bus.replay(event_type="approval.resolved.v1")
        assert len(requested) == 1
        assert len(resolved) == 1
        assert resolved[0].payload["decision"] == "approved"
        assert grace.stats()["requests_resolved"] == 1

    asyncio.run(_run())
