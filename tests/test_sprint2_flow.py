"""Integration tests for the Sprint 2 Paige-Ellie-Penny flow."""

import asyncio
from datetime import datetime, timezone

from agents.ellie import EllieAgent
from agents.iris import IrisAgent
from agents.paige import PaigeAgent
from agents.penny import PennyAgent
from agents.sam import SamAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CustomerQueryV1
from shared.knowledge import DocumentStore, load_default_documents
from shared.observability.tracer import Tracer


def test_sprint2_end_to_end() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-test")

        vera = VeraAgent(bus=bus)
        sam = SamAgent(bus=bus)
        ellie = EllieAgent(bus=bus)
        paige = PaigeAgent(
            bus=bus,
            document_store=DocumentStore(load_default_documents()),
            memory_lookup=lambda cid, q: ellie.recall(cid, q),
        )
        penny = PennyAgent(bus=bus)
        iris = IrisAgent(bus=bus, tracer=tracer)

        for agent in [vera, sam, ellie, paige, penny, iris]:
            await agent.start()

        # A returning customer asks a grounded question.
        q1 = CustomerQueryV1(
            query_id="q1",
            customer_id="CUST-42",
            channel="chat",
            question="What are my platinum rerouting rights during a port closure?",
            asked_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="raw.customer.query.v1",
                producer="test",
                correlation_id="thread-42",
                payload=q1.model_dump(),
            )
        )

        # Same customer returns on a different channel.
        q2 = CustomerQueryV1(
            query_id="q2",
            customer_id="CUST-42",
            channel="email",
            question="My pharma shipment needs temperature control.",
            asked_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="raw.customer.query.v1",
                producer="test",
                correlation_id="thread-42",
                payload=q2.model_dump(),
            )
        )

        responses = await bus.replay(event_type="customer.response.v1")
        assert len(responses) == 2
        assert responses[0].payload["fallback_to_human"] is False
        assert responses[1].payload["fallback_to_human"] is False

        # Ellie should have memory across both channels.
        recent_turns = ellie.memory.get_recent_context("CUST-42")
        channels = {turn.channel for turn in recent_turns}
        assert "chat" in channels
        assert "email" in channels

        # Penny routes a complex task expensively and a simple task cheaply.
        cheap = await penny.invoke(task_id="t1", task_type="faq", prompt="What is my shipment status?")
        expensive = await penny.invoke(
            task_id="t2",
            task_type="detective",
            prompt="Investigate this suspicious reroute request.",
        )
        assert cheap.model_tier == "cheap"
        assert expensive.model_tier == "expensive"
        assert cheap.estimated_usd < expensive.estimated_usd

        # Iris traces everything.
        dashboard = iris.dashboard()
        assert dashboard["total_events_on_bus"] >= 10

    asyncio.run(_run())
