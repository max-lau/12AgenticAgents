"""Unit tests for Penny — The Producer."""

import asyncio

from agents.penny import PennyAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus


def test_penny_routes_cheap_tasks() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        penny = PennyAgent(bus=bus)
        await vera.start()
        result = await penny.invoke(task_id="t1", task_type="status_check", prompt="What is my shipment status?")
        assert result.model_tier == "cheap"
        invocations = await bus.replay(event_type="model.invoked.v1")
        assert len(invocations) == 1

    asyncio.run(_run())


def test_penny_escalates_complex_tasks() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        penny = PennyAgent(bus=bus)
        await vera.start()
        result = await penny.invoke(
            task_id="t2",
            task_type="detective",
            prompt="Investigate this suspicious reroute request with forged signatures.",
        )
        assert result.model_tier == "expensive"
        invocations = await bus.replay(event_type="model.invoked.v1")
        assert len(invocations) == 1

    asyncio.run(_run())


def test_penny_cheaper_than_no_routing() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        penny = PennyAgent(bus=bus)
        await vera.start()

        cheap_result = await penny.invoke(task_id="t3", task_type="faq", prompt="What happens in a port closure?")
        expensive_result = await penny.invoke(
            task_id="t4",
            task_type="fraud_review",
            prompt="Investigate this fraud.",
        )
        assert cheap_result.estimated_usd < expensive_result.estimated_usd

    asyncio.run(_run())
