"""Unit tests for Vera — The Perfectionist."""

import asyncio
from datetime import datetime, timezone

import pytest

from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import PortClosureV1


def _valid_port_closure() -> EventEnvelope:
    payload = PortClosureV1(
        port_code="USLAX",
        closure_reason="Labor strike",
        estimated_duration_hours=72,
        authority_reference="PA-12345",
        announced_at=datetime.now(timezone.utc),
    )
    return EventEnvelope(
        event_type="raw.port.closure.v1",
        producer="test",
        correlation_id="incident-123",
        payload=payload.model_dump(),
    )


def test_vera_forwards_valid_event() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        await vera.start()

        await bus.publish(_valid_port_closure())
        canonical = await bus.replay(event_type="port.closure.v1")
        assert len(canonical) == 1
        assert canonical[0].producer == "vera.v1"

    asyncio.run(_run())


def test_vera_dead_letters_invalid_event() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        await vera.start()

        bad = EventEnvelope(
            event_type="raw.port.closure.v1",
            producer="test",
            correlation_id="incident-bad",
            payload={"port_code": "X"},
        )
        await bus.publish(bad)

        dead = await bus.replay(event_type="dead.letter.v1")
        assert len(dead) == 1
        assert dead[0].payload["original_event_id"] == bad.event_id

    asyncio.run(_run())
