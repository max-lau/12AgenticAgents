"""LLM client abstraction for optional Stage 2 real-language-model integration.

The abstract LLMClient lets agents generate natural-language output without
hard-coding a specific provider. DeepSeekLLMClient is the first concrete
implementation.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from shared.llm.deepseek_client import DeepSeekClient


@dataclass
class LLMResult:
    """Result of a single LLM generation call."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_usd: float
    latency_ms: float


class LLMClient(ABC):
    """Abstract LLM client for agent-generated narrative text."""

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system: str = "You are a helpful assistant.",
        model: str = "cheap",
    ) -> LLMResult:
        """Generate text and return token/cost metadata."""
        ...


class DeepSeekLLMClient(LLMClient):
    """
    DeepSeek-backed LLM client.

    Maps agent-facing tier names ('cheap', 'expensive') to DeepSeek model IDs.
    Tracks aggregate cost and invocation count across all agents that share it.
    """

    MODEL_MAP = {
        "cheap": "deepseek-v4-flash",
        "expensive": "deepseek-v4-pro",
    }

    def __init__(self, deepseek_client: DeepSeekClient) -> None:
        self._client = deepseek_client
        self.total_cost_usd = 0.0
        self.total_invocations = 0
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    async def generate(
        self,
        prompt: str,
        system: str = "You are a helpful assistant.",
        model: str = "cheap",
    ) -> LLMResult:
        ds_model = self.MODEL_MAP.get(model, model)
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        ds_result = await self._client.chat(model=ds_model, messages=messages)
        self.total_cost_usd += ds_result.estimated_usd
        self.total_invocations += 1
        self.total_input_tokens += ds_result.input_tokens
        self.total_output_tokens += ds_result.output_tokens
        return LLMResult(
            text=ds_result.text,
            model=ds_result.model,
            input_tokens=ds_result.input_tokens,
            output_tokens=ds_result.output_tokens,
            estimated_usd=ds_result.estimated_usd,
            latency_ms=ds_result.latency_ms,
        )
