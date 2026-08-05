"""Vera — The Perfectionist.

Structured Output Agent: enforces Pydantic JSON schemas on every event,
retries on parse/validation errors, and dead-letters persistent failures.
"""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ValidationError

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import DeadLetterV1, ValidationFailedV1
from shared.registry import validate_payload


class VeraAgent:
    """
    Every event passes through Vera before other agents see it.

    Agents publish to the raw topic (e.g. raw.crisis.declared.v1).
    Vera validates, then republishes to the canonical topic
    (e.g. crisis.declared.v1) if clean.
    """

    def __init__(self, bus: EventBus, max_retries: int = 2, producer_tag: str = "vera.v1") -> None:
        self.bus = bus
        self.max_retries = max_retries
        self.producer_tag = producer_tag
        self._stats = {"validated": 0, "failed": 0, "dead_lettered": 0}

    async def start(self) -> None:
        """Subscribe to all raw.* topics known at boot time."""
        raw_topics = [
            "raw.port.closure.v1",
            "raw.crisis.declared.v1",
            "raw.customer.query.v1",
            "raw.customer.response.v1",
            "raw.memory.stored.v1",
            "raw.model.invoked.v1",
            "raw.fraud.suspected.v1",
            "raw.investigation.complete.v1",
            "raw.tool.invoked.v1",
            "raw.reroute.plan.v1",
            "raw.strategy.recommended.v1",
            "raw.approval.requested.v1",
            "raw.approval.resolved.v1",
            "raw.crisis.resolved.v1",
            "raw.evaluation.complete.v1",
            "raw.playbook.improved.v1",
            "raw.alert.triggered.v1",
            "raw.canary.started.v1",
            "raw.canary.completed.v1",
            "raw.pattern.cataloged.v1",
        ]
        for event_type in raw_topics:
            await self.bus.subscribe(event_type, self._on_raw_event)

    async def _on_raw_event(self, envelope: EventEnvelope) -> None:
        canonical_type = envelope.event_type.replace("raw.", "", 1)
        payload = envelope.payload
        attempt = 0
        last_errors: list[dict[str, str]] = []

        while attempt < self.max_retries:
            attempt += 1
            try:
                validate_payload(canonical_type, payload)
                # Validation succeeded: republish to canonical topic.
                clean = envelope.model_copy(
                    update={
                        "event_type": canonical_type,
                        "producer": self.producer_tag,
                        "causation_id": envelope.event_id,
                    }
                )
                await self.bus.publish(clean)
                self._stats["validated"] += 1
                return
            except ValidationError as exc:
                last_errors = [{"loc": ".".join(str(x) for x in e["loc"]), "msg": e["msg"]} for e in exc.errors()]
                payload = self._attempt_correction(payload, exc)
            except ValueError as exc:
                last_errors = [{"loc": "event_type", "msg": str(exc)}]
                break

        # Persistent failure: emit validation.failed and dead.letter events.
        self._stats["failed"] += 1
        await self._emit_failure_events(envelope, canonical_type, attempt, last_errors)

    def _attempt_correction(self, payload: dict[str, Any], error: ValidationError) -> dict[str, Any]:
        """
        Stage 1 correction is intentionally minimal.

        In Stage 2 this becomes an LLM call that uses the validation error
        as a correction prompt. For now we retry the same payload so the
        retry/dead-letter mechanics are visible.
        """
        return payload

    async def _emit_failure_events(
        self,
        envelope: EventEnvelope,
        canonical_type: str,
        attempt_number: int,
        errors: list[dict[str, str]],
    ) -> None:
        failed_payload = ValidationFailedV1(
            original_event_id=envelope.event_id,
            original_event_type=envelope.event_type,
            attempt_number=attempt_number,
            max_attempts=self.max_retries,
            errors=errors,
            raw_payload=envelope.payload,
        )
        failed_event = EventEnvelope(
            event_type="validation.failed.v1",
            producer=self.producer_tag,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
            payload=failed_payload.model_dump(),
        )
        await self.bus.publish(failed_event)

        dead_payload = DeadLetterV1(
            original_event_id=envelope.event_id,
            original_event_type=envelope.event_type,
            failure_reason="Schema validation failed after max retries",
            final_errors=errors,
            raw_payload=envelope.payload,
        )
        dead_event = EventEnvelope(
            event_type="dead.letter.v1",
            producer=self.producer_tag,
            correlation_id=envelope.correlation_id,
            causation_id=failed_event.event_id,
            payload=dead_payload.model_dump(),
        )
        await self.bus.publish(dead_event)
        self._stats["dead_lettered"] += 1

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
