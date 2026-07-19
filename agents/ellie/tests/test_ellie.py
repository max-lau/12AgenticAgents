"""Unit tests for Ellie — The Confidant."""

import asyncio
from datetime import datetime, timezone

from agents.ellie import EllieAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CustomerQueryV1


def test_ellie_remembers_across_channels() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        ellie = EllieAgent(bus=bus)
        await ellie.start()

        for channel in ["chat", "email"]:
            query = CustomerQueryV1(
                query_id=f"q-{channel}",
                customer_id="CUST-42",
                channel=channel,  # type: ignore[arg-type]
                question="My pharma shipment is temperature sensitive.",
                asked_at=datetime.now(timezone.utc),
            )
            await bus.publish(
                EventEnvelope(
                    event_type="customer.query.v1",
                    producer="test",
                    correlation_id="thread-42",
                    payload=query.model_dump(),
                )
            )

        context = ellie.recall("CUST-42", "temperature sensitive")
        assert "chat" in context
        assert "email" in context
        assert ellie.stats()["queries_stored"] == 2

    asyncio.run(_run())
