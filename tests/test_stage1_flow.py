"""Integration tests for the Stage 1 Sam-Vera-Iris flow."""

import asyncio

from agents.iris import IrisAgent
from agents.sam import SamAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.observability.tracer import Tracer
from simulators.port_authority import PortAuthoritySimulator, simulate_port_closure_burst


async def _run_port_closure_once() -> None:
    bus = InMemoryEventBus()
    tracer = Tracer(service_name="iris-test")
    vera = VeraAgent(bus=bus)
    sam = SamAgent(bus=bus)
    iris = IrisAgent(bus=bus, tracer=tracer)

    await vera.start()
    await sam.start()
    await iris.start()

    sim = PortAuthoritySimulator(port_code="USLAX")
    original = sim.generate_closure()

    # Send the same closure three times.
    await bus.publish(original)
    await bus.publish(sim.generate_duplicate(original))
    await bus.publish(sim.generate_duplicate(original))

    crisis_events = await bus.replay(event_type="crisis.declared.v1")
    assert len(crisis_events) == 1, "Crisis should be declared exactly once"
    assert crisis_events[0].payload["port_code"] == "USLAX"


def test_port_closure_declares_crisis_once() -> None:
    asyncio.run(_run_port_closure_once())


async def _run_malformed_dead_letter() -> None:
    bus = InMemoryEventBus()
    vera = VeraAgent(bus=bus)
    await vera.start()

    sim = PortAuthoritySimulator()
    malformed = sim.generate_malformed()
    await bus.publish(malformed)

    validation_failures = await bus.replay(event_type="validation.failed.v1")
    assert len(validation_failures) >= 1

    dead_letters = await bus.replay(event_type="dead.letter.v1")
    assert len(dead_letters) >= 1, "Malformed event should produce a dead.letter.v1 event"


def test_malformed_event_dead_lettered() -> None:
    asyncio.run(_run_malformed_dead_letter())


async def _run_full_burst() -> None:
    bus = InMemoryEventBus()
    tracer = Tracer(service_name="iris-test")
    vera = VeraAgent(bus=bus)
    sam = SamAgent(bus=bus)
    iris = IrisAgent(bus=bus, tracer=tracer)

    await vera.start()
    await sam.start()
    await iris.start()

    burst = simulate_port_closure_burst()
    for envelope in burst:
        await bus.publish(envelope)

    # 1 valid closure → 1 crisis, plus validation/dead-letter for malformed.
    crises = await bus.replay(event_type="crisis.declared.v1")
    assert len(crises) == 1

    dashboard = iris.dashboard()
    assert dashboard["total_events_on_bus"] >= 5
    assert dashboard["trace_summary"]["events_by_producer"]["sam.v1"] == 1


def test_full_burst() -> None:
    asyncio.run(_run_full_burst())
