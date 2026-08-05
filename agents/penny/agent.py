"""Penny — The Producer.

Cost-Aware Agent Router: token budgeting, model routing by complexity/cost,
early exit on confidence, and cost-per-decision analytics.

Stage 2 upgrade: optionally routes real calls through DeepSeek API.
"""

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import ModelInvokedV1


@dataclass
class ModelResult:
    """Output of a Penny-routed model invocation."""

    text: str
    model_tier: str
    input_tokens: int
    output_tokens: int
    estimated_usd: float
    latency_ms: float
    confidence: float
    model_name: str = ""  # Actual model identifier, e.g. deepseek-v4-flash


class PennyAgent:
    """
    Penny sits between a task and the model that executes it.

    She classifies complexity, routes to the cheapest capable model,
    supports early exit, and emits cost analytics for Iris to trace.

    In Stage 2, pass a DeepSeek client and set use_real_llm=True to make
    real API calls. By default Penny simulates invocations so tests and
    demos run without external credentials.
    """

    COST_PER_1K_TOKENS = {
        "cheap": 0.0005,
        "expensive": 0.03,
    }

    MODEL_MAP = {
        "cheap": "deepseek-v4-flash",
        "expensive": "deepseek-v4-pro",
    }

    def __init__(
        self,
        bus: EventBus,
        producer_tag: str = "penny.v1",
        cheap_confidence_threshold: float = 0.7,
        deepseek_client: Any | None = None,
        use_real_llm: bool = False,
    ) -> None:
        self.bus = bus
        self.producer_tag = producer_tag
        self.cheap_confidence_threshold = cheap_confidence_threshold
        self.deepseek_client = deepseek_client
        self.use_real_llm = use_real_llm
        self._stats = {
            "invocations": 0,
            "cheap_calls": 0,
            "expensive_calls": 0,
            "early_exits": 0,
            "total_usd": 0.0,
        }

    async def start(self) -> None:
        """Penny is a pull-style service; no inbound subscriptions in Stage 1."""
        pass

    async def invoke(
        self,
        task_id: str,
        task_type: str,
        prompt: str,
        early_exit: bool = True,
    ) -> ModelResult:
        """
        Route a task to the cheapest capable model.

        If early_exit is True and the cheap model is confident enough,
        skip the expensive model entirely.
        """
        tier = self._classify_tier(task_type, prompt)
        result = await self._call_model(task_id, task_type, tier, prompt)

        if early_exit and tier == "cheap" and result.confidence >= self.cheap_confidence_threshold:
            self._stats["early_exits"] += 1
        elif early_exit and tier == "cheap" and result.confidence < self.cheap_confidence_threshold:
            # Escalate to expensive model.
            result = await self._call_model(task_id, task_type, "expensive", prompt)

        self._stats["invocations"] += 1
        self._stats["total_usd"] += result.estimated_usd
        await self._emit_invocation(task_id, task_type, result)
        return result

    def _real_llm_available(self) -> bool:
        return self.use_real_llm and self.deepseek_client is not None

    async def _call_model(
        self,
        task_id: str,
        task_type: str,
        tier: str,
        prompt: str,
    ) -> ModelResult:
        if self._real_llm_available():
            try:
                return await self._call_deepseek(task_id, task_type, tier, prompt)
            except Exception:
                # Fallback to simulation on any API failure so the ensemble stays up.
                pass
        return self._simulate_model(task_id, task_type, tier, prompt)

    async def _call_deepseek(
        self,
        task_id: str,
        task_type: str,
        tier: str,
        prompt: str,
    ) -> ModelResult:
        model = self.MODEL_MAP[tier]
        messages = [
            {"role": "system", "content": f"You are a helpful assistant specialized in {task_type}."},
            {"role": "user", "content": prompt},
        ]
        ds_result = await self.deepseek_client.chat(model=model, messages=messages)

        if tier == "cheap":
            self._stats["cheap_calls"] += 1
        else:
            self._stats["expensive_calls"] += 1

        # Map DeepSeek result to Penny's model result shape.
        # Confidence is not returned by the API; infer from model tier.
        confidence = 0.78 if tier == "cheap" else 0.88

        return ModelResult(
            text=ds_result.text,
            model_tier=tier,
            input_tokens=ds_result.input_tokens,
            output_tokens=ds_result.output_tokens,
            estimated_usd=ds_result.estimated_usd,
            latency_ms=ds_result.latency_ms,
            confidence=confidence,
            model_name=model,
        )

    def _simulate_model(
        self,
        task_id: str,
        task_type: str,
        tier: str,
        prompt: str,
    ) -> ModelResult:
        start = time.perf_counter()
        # Simulated latency and confidence.
        latency_ms = 15.0 if tier == "cheap" else 250.0

        input_tokens = len(prompt.split())
        output_tokens = 40 if tier == "cheap" else 120
        estimated_usd = (input_tokens + output_tokens) / 1000.0 * self.COST_PER_1K_TOKENS[tier]

        # Simulated confidence: cheap model is confident on short/simple prompts.
        base_confidence = 0.85 if tier == "expensive" else 0.75
        confidence = min(1.0, base_confidence + 0.05 * (len(prompt) < 50))

        text = f"[{tier}_model_output] Processed {task_type} with {input_tokens} tokens."

        if tier == "cheap":
            self._stats["cheap_calls"] += 1
        else:
            self._stats["expensive_calls"] += 1

        return ModelResult(
            text=text,
            model_tier=tier,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_usd=estimated_usd,
            latency_ms=(time.perf_counter() - start) * 1000.0 + latency_ms,
            confidence=confidence,
            model_name=self.MODEL_MAP.get(tier, tier),
        )

    async def _emit_invocation(self, task_id: str, task_type: str, result: ModelResult) -> None:
        payload = ModelInvokedV1(
            task_id=task_id,
            task_type=task_type,
            model_tier=result.model_tier,  # type: ignore[arg-type]
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            estimated_usd=result.estimated_usd,
            latency_ms=result.latency_ms,
            invoked_at=datetime.now(timezone.utc),
        )
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.model.invoked.v1",
                producer=self.producer_tag,
                correlation_id=f"cost-{task_id}",
                payload=payload.model_dump(),
                cost_meta={
                    "estimated_usd": result.estimated_usd,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "model": result.model_name or result.model_tier,
                },
            )
        )

    @staticmethod
    def _classify_tier(task_type: str, prompt: str) -> str:
        """Heuristic complexity classifier."""
        complex_signals = ["fraud", "investigate", "negotiate", "debate", "reason"]
        if task_type in {"detective", "war_room", "reflection"}:
            return "expensive"
        if any(signal in prompt.lower() for signal in complex_signals):
            return "expensive"
        if len(prompt.split()) > 80:
            return "expensive"
        return "cheap"

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
