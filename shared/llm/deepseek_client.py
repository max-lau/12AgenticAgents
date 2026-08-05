"""DeepSeek API client for Stage 2 real LLM integration.

Uses the OpenAI-compatible chat completions endpoint. Designed to be
swapped in behind Penny's cost-aware router.
"""

import os
from dataclasses import dataclass
from typing import Any

import httpx


DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_CHAT_ENDPOINT = "/chat/completions"

# Pricing per 1M tokens (USD) as of 2026.
PRICING_PER_1M_TOKENS: dict[str, dict[str, float]] = {
    "deepseek-v4-flash": {
        "input": 0.14,
        "output": 0.28,
    },
    "deepseek-v4-pro": {
        "input": 0.435,
        "output": 0.87,
    },
}


@dataclass
class DeepSeekResult:
    """Result of a DeepSeek chat completion call."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_usd: float
    latency_ms: float


class DeepSeekClient:
    """
    Thin async client for DeepSeek's API.

    Reads the API key from the DEEPSEEK_API_KEY environment variable by
    default. Falls back to an explicitly provided key.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = DEEPSEEK_BASE_URL,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("DEEPSEEK_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "DeepSeek API key is required. Set DEEPSEEK_API_KEY environment variable."
            )
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> DeepSeekResult:
        """Call DeepSeek chat completions and return a structured result."""
        import time

        url = f"{self.base_url}{DEEPSEEK_CHAT_ENDPOINT}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        start = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        latency_ms = (time.perf_counter() - start) * 1000.0

        choice = data["choices"][0]
        message = choice.get("message", {})
        text = message.get("content", "")

        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)

        estimated_usd = self._estimate_cost(model, input_tokens, output_tokens)

        return DeepSeekResult(
            text=text,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_usd=estimated_usd,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
        """Estimate USD cost from token counts and model pricing."""
        pricing = PRICING_PER_1M_TOKENS.get(model, {"input": 0.5, "output": 1.0})
        input_cost = (input_tokens / 1_000_000.0) * pricing["input"]
        output_cost = (output_tokens / 1_000_000.0) * pricing["output"]
        return round(input_cost + output_cost, 6)

    def is_available(self) -> bool:
        """Return True if the client has an API key configured."""
        return bool(self.api_key)
