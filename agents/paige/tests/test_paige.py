"""Unit tests for Paige — The Librarian."""

import asyncio
from datetime import datetime, timezone

import pytest

from agents.paige import PaigeAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CustomerQueryV1
from shared.knowledge import Document, DocumentStore

from conftest import FakeLLMClient


def _make_store() -> DocumentStore:
    docs = [
        Document(
            doc_id="faq-1",
            title="Port Closure FAQ",
            content="When a port closes, Meridian reroutes automatically and emails updates.",
            source="FAQ",
            tags=["faq"],
        ),
        Document(
            doc_id="contract-1",
            title="Platinum Contract",
            content="Platinum customers get proactive rerouting within four hours.",
            source="Contracts",
            tags=["contract"],
        ),
    ]
    return DocumentStore(docs)


def test_paige_answers_with_citations() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        paige = PaigeAgent(bus=bus, document_store=_make_store())
        await vera.start()
        await paige.start()

        query = CustomerQueryV1(
            query_id="q1",
            customer_id="CUST-42",
            channel="chat",
            question="What happens when a port closes?",
            asked_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="raw.customer.query.v1",
                producer="test",
                correlation_id="thread-1",
                payload=query.model_dump(),
            )
        )

        responses = await bus.replay(event_type="customer.response.v1")
        assert len(responses) == 1
        payload = responses[0].payload
        assert len(payload["citations"]) > 0
        assert payload["fallback_to_human"] is False

    asyncio.run(_run())


def test_paige_falls_back_when_grounding_is_weak() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        paige = PaigeAgent(bus=bus, document_store=_make_store())
        await vera.start()
        await paige.start()

        query = CustomerQueryV1(
            query_id="q2",
            customer_id="CUST-7",
            channel="email",
            question="What is the CEO's favorite color?",
            asked_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="raw.customer.query.v1",
                producer="test",
                correlation_id="thread-2",
                payload=query.model_dump(),
            )
        )

        responses = await bus.replay(event_type="customer.response.v1")
        assert len(responses) == 1
        assert responses[0].payload["fallback_to_human"] is True

    asyncio.run(_run())


def test_paige_uses_llm_client_when_available() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        fake_llm = FakeLLMClient(response_text="LLM-generated answer.")
        paige = PaigeAgent(
            bus=bus,
            document_store=_make_store(),
            llm_client=fake_llm,
        )
        await vera.start()
        await paige.start()

        query = CustomerQueryV1(
            query_id="q3",
            customer_id="CUST-42",
            channel="chat",
            question="What happens when a port closes?",
            asked_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="raw.customer.query.v1",
                producer="test",
                correlation_id="thread-3",
                payload=query.model_dump(),
            )
        )

        responses = await bus.replay(event_type="customer.response.v1")
        assert len(responses) == 1
        payload = responses[0].payload
        assert payload["answer"] == "LLM-generated answer."
        assert payload["fallback_to_human"] is False
        assert paige.stats()["llm_invocations"] == 1

    asyncio.run(_run())
