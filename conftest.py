"""Shared pytest fixtures and helpers for the-twelve."""

from shared.llm import LLMClient, LLMResult


class FakeLLMClient(LLMClient):
    """Test double for LLMClient. Returns configurable canned responses."""

    def __init__(
        self,
        response_text: str = "Fake LLM response.",
        model: str = "fake-model",
        input_tokens: int = 10,
        output_tokens: int = 5,
        estimated_usd: float = 0.0001,
        latency_ms: float = 1.0,
    ) -> None:
        self.response_text = response_text
        self.model = model
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.estimated_usd = estimated_usd
        self.latency_ms = latency_ms
        self.calls: list[tuple[str, str, str]] = []

    async def generate(
        self,
        prompt: str,
        system: str = "You are a helpful assistant.",
        model: str = "cheap",
    ) -> LLMResult:
        self.calls.append((prompt, system, model))
        return LLMResult(
            text=self.response_text,
            model=self.model,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            estimated_usd=self.estimated_usd,
            latency_ms=self.latency_ms,
        )
