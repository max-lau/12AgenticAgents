"""Unit tests for Penny's DeepSeek real-LLM integration path."""

import asyncio
from unittest import mock

from agents.penny import PennyAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.llm import DeepSeekClient


class FakeDeepSeekResult:
    """Stub result returned by a mocked DeepSeek client."""

    def __init__(self, text: str, model: str, input_tokens: int, output_tokens: int) -> None:
        self.text = text
        self.model = model
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.estimated_usd = 0.000123
        self.latency_ms = 150.0


def test_penny_uses_deepseek_when_real_llm_enabled() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        await vera.start()

        fake_client = mock.AsyncMock(spec=DeepSeekClient)
        fake_client.chat.return_value = FakeDeepSeekResult(
            text="DeepSeek says hello",
            model="deepseek-v4-flash",
            input_tokens=10,
            output_tokens=5,
        )

        penny = PennyAgent(bus=bus, deepseek_client=fake_client, use_real_llm=True)
        result = await penny.invoke(
            task_id="t-ds",
            task_type="faq",
            prompt="Say hello.",
        )

        assert result.text == "DeepSeek says hello"
        assert result.model_tier == "cheap"
        assert result.model_name == "deepseek-v4-flash"
        fake_client.chat.assert_awaited_once()

        invocations = await bus.replay(event_type="model.invoked.v1")
        assert len(invocations) == 1
        assert invocations[0].cost_meta.model == "deepseek-v4-flash"

    asyncio.run(_run())


def test_penny_simulates_when_real_llm_disabled() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        await vera.start()

        fake_client = mock.AsyncMock(spec=DeepSeekClient)
        penny = PennyAgent(bus=bus, deepseek_client=fake_client, use_real_llm=False)
        result = await penny.invoke(
            task_id="t-sim",
            task_type="faq",
            prompt="Say hello.",
        )

        assert "model_output" in result.text
        fake_client.chat.assert_not_awaited()

    asyncio.run(_run())


def test_penny_simulates_when_deepseek_client_missing() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        penny = PennyAgent(bus=bus, use_real_llm=True)
        result = await penny.invoke(
            task_id="t-noclient",
            task_type="faq",
            prompt="Say hello.",
        )

        assert "model_output" in result.text
        assert result.model_tier == "cheap"

    asyncio.run(_run())
