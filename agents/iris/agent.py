"""Iris — The Watchtower.

Production Agent with Observability: traces every event, builds a
live dashboard, supports end-to-end replay by correlation_id,
and actively alerts on anomalies, canary regressions, and rollback
conditions.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import AlertTriggeredV1, CanaryCompletedV1, CanaryStartedV1
from shared.observability.tracer import Tracer, get_tracer


DEFAULT_ALERT_RULES: dict[str, Any] = {
    "dead_letter_rate_threshold": 0.05,
    "validation_failure_rate_threshold": 0.10,
    "high_cost_usd_threshold": 5_000.0,
    "canary_error_rate_delta_threshold": 0.05,
}


class IrisAgent:
    """
    Iris subscribes to every event type and records a structured trace.
    In Stage 1 this is a local tracer; in Stage 2 it forwards to
    LangSmith/Arize.

    Sprint 4 upgrades:
    - Alert rules: dead-letter rate, validation failures, high-cost events.
    - Canary tracking: monitors canary.started and canary.completed.
    - Rollback signaling: emits a critical alert when a canary rolls back.
    """

    def __init__(
        self,
        bus: EventBus,
        tracer: Tracer | None = None,
        producer_tag: str = "iris.v1",
        alert_rules: dict[str, Any] | None = None,
    ) -> None:
        self.bus = bus
        self.tracer = tracer or get_tracer()
        self.producer_tag = producer_tag
        self._alert_rules = {**DEFAULT_ALERT_RULES, **(alert_rules or {})}
        self._subscribed_types: set[str] = set()
        self._active_alerts: list[dict[str, Any]] = []
        self._canaries: dict[str, dict[str, Any]] = {}
        self._alerted_ids: set[str] = set()

    async def start(self) -> None:
        """Subscribe to all events, including raw, canonical, and dead-letter."""
        for event_type in [
            "raw.port.closure.v1",
            "port.closure.v1",
            "raw.crisis.declared.v1",
            "crisis.declared.v1",
            "raw.customer.query.v1",
            "customer.query.v1",
            "raw.customer.response.v1",
            "customer.response.v1",
            "raw.memory.stored.v1",
            "memory.stored.v1",
            "raw.model.invoked.v1",
            "model.invoked.v1",
            "raw.fraud.suspected.v1",
            "fraud.suspected.v1",
            "raw.investigation.complete.v1",
            "investigation.complete.v1",
            "raw.tool.invoked.v1",
            "tool.invoked.v1",
            "raw.reroute.plan.v1",
            "reroute.plan.v1",
            "raw.strategy.recommended.v1",
            "strategy.recommended.v1",
            "raw.approval.requested.v1",
            "approval.requested.v1",
            "raw.approval.resolved.v1",
            "approval.resolved.v1",
            "raw.crisis.resolved.v1",
            "crisis.resolved.v1",
            "raw.evaluation.complete.v1",
            "evaluation.complete.v1",
            "raw.playbook.improved.v1",
            "playbook.improved.v1",
            "raw.alert.triggered.v1",
            "alert.triggered.v1",
            "raw.canary.started.v1",
            "canary.started.v1",
            "raw.canary.completed.v1",
            "canary.completed.v1",
            "validation.failed.v1",
            "dead.letter.v1",
        ]:
            await self.bus.subscribe(event_type, self._on_event)
            self._subscribed_types.add(event_type)

    async def _on_event(self, envelope: EventEnvelope) -> None:
        latency_ms = self._estimate_latency(envelope)
        extra = {
            "subscribed_types": sorted(self._subscribed_types),
            "latency_ms": latency_ms,
        }
        self.tracer.trace_event(envelope, extra=extra)

        if envelope.event_type in {"canary.started.v1", "raw.canary.started.v1"}:
            self._track_canary_started(envelope)
        elif envelope.event_type in {"canary.completed.v1", "raw.canary.completed.v1"}:
            await self._handle_canary_completed(envelope)

        await self._evaluate_alert_rules(envelope)

    def _track_canary_started(self, envelope: EventEnvelope) -> None:
        canary = CanaryStartedV1(**envelope.payload)
        self._canaries[canary.canary_id] = {
            "canary_id": canary.canary_id,
            "improvement_id": canary.improvement_id,
            "traffic_percent": canary.traffic_percent,
            "control_group_percent": canary.control_group_percent,
            "started_at": canary.started_at,
            "status": "running",
        }

    async def _handle_canary_completed(self, envelope: EventEnvelope) -> None:
        canary = CanaryCompletedV1(**envelope.payload)
        record = self._canaries.get(canary.canary_id, {})
        record["status"] = canary.result
        record["completed_at"] = canary.completed_at
        record["reason"] = canary.reason
        self._canaries[canary.canary_id] = record

        if canary.result == "rolled_back":
            await self._emit_alert(
                alert_type="canary_rollback",
                severity="critical",
                message=(
                    f"Canary {canary.canary_id} for improvement {canary.improvement_id} "
                    f"rolled back: {canary.reason}"
                ),
                source_event_id=envelope.event_id,
                correlation_id=envelope.correlation_id,
                causation_id=envelope.event_id,
            )
            return

        # Emit a warning alert if the treatment group regressed beyond threshold.
        delta = canary.treatment_metrics.get("error_rate", 0.0) - canary.control_metrics.get("error_rate", 0.0)
        threshold = self._alert_rules["canary_error_rate_delta_threshold"]
        if delta > threshold:
            await self._emit_alert(
                alert_type="canary_regression",
                severity="warning",
                message=(
                    f"Canary {canary.canary_id} treatment error_rate delta ({delta:.3f}) "
                    f"exceeds threshold ({threshold:.3f})"
                ),
                source_event_id=envelope.event_id,
                correlation_id=envelope.correlation_id,
                causation_id=envelope.event_id,
            )

    async def _evaluate_alert_rules(self, envelope: EventEnvelope) -> None:
        summary = self.tracer.summary()
        total_events = summary.get("total_events", 0) or 1
        events_by_type = summary.get("events_by_type", {})

        # Dead-letter rate alert.
        bus_dead_letters = len(self.bus.dead_letters())
        explicit_dead_letters = events_by_type.get("dead.letter.v1", 0)
        dead_letter_count = bus_dead_letters + explicit_dead_letters
        dead_letter_rate = dead_letter_count / total_events
        threshold = self._alert_rules["dead_letter_rate_threshold"]
        if dead_letter_rate > threshold:
            await self._emit_alert(
                alert_type="dead_letter_rate",
                severity="critical" if dead_letter_rate > 2 * threshold else "warning",
                message=(
                    f"Dead-letter rate {dead_letter_rate:.3f} exceeds threshold {threshold:.3f}"
                ),
                source_event_id=envelope.event_id,
                correlation_id=envelope.correlation_id,
                causation_id=envelope.event_id,
            )

        # Validation failure rate alert.
        validation_failures = events_by_type.get("validation.failed.v1", 0)
        validation_rate = validation_failures / total_events
        threshold = self._alert_rules["validation_failure_rate_threshold"]
        if validation_rate > threshold:
            await self._emit_alert(
                alert_type="validation_failure_rate",
                severity="warning",
                message=(
                    f"Validation failure rate {validation_rate:.3f} exceeds "
                    f"threshold {threshold:.3f}"
                ),
                source_event_id=envelope.event_id,
                correlation_id=envelope.correlation_id,
                causation_id=envelope.event_id,
            )

        # High-cost event alert.
        if envelope.event_type in {"model.invoked.v1", "raw.model.invoked.v1"}:
            cost = envelope.payload.get("estimated_usd", 0.0)
            threshold = self._alert_rules["high_cost_usd_threshold"]
            if cost > threshold:
                await self._emit_alert(
                    alert_type="high_cost_event",
                    severity="warning",
                    message=(
                        f"Model invocation cost ${cost:,.2f} exceeds threshold ${threshold:,.2f}"
                    ),
                    source_event_id=envelope.event_id,
                    correlation_id=envelope.correlation_id,
                    causation_id=envelope.event_id,
                )

    async def _emit_alert(
        self,
        alert_type: str,
        severity: str,
        message: str,
        source_event_id: str,
        correlation_id: str,
        causation_id: str | None,
    ) -> None:
        alert_id = f"ALR-{uuid4().hex[:8].upper()}"
        dedupe_key = f"{alert_type}:{correlation_id}:{source_event_id}"
        if dedupe_key in self._alerted_ids:
            return
        self._alerted_ids.add(dedupe_key)

        payload = AlertTriggeredV1(
            alert_id=alert_id,
            alert_type=alert_type,
            severity=severity,  # type: ignore[arg-type]
            message=message,
            source_event_id=source_event_id,
            triggered_at=datetime.now(timezone.utc),
        )
        event = EventEnvelope(
            event_type="raw.alert.triggered.v1",
            producer=self.producer_tag,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload.model_dump(),
        )
        await self.bus.publish(event)
        self._active_alerts.append({
            "alert_id": alert_id,
            "alert_type": alert_type,
            "severity": severity,
            "message": message,
        })

    @staticmethod
    def _estimate_latency(envelope: EventEnvelope) -> float:
        """Very rough latency estimate from event timestamp to now."""
        now = datetime.now(timezone.utc)
        if envelope.timestamp.tzinfo is None:
            return 0.0
        return (now - envelope.timestamp).total_seconds() * 1000.0

    async def replay(self, correlation_id: str) -> list[EventEnvelope]:
        """Replay every event for a given business thread."""
        return await self.bus.replay(correlation_id=correlation_id)

    def _health_score(self) -> float:
        """Simple health score: 1.0 minus penalties for active alerts and canary rollbacks."""
        score = 1.0
        critical_count = sum(1 for a in self._active_alerts if a["severity"] == "critical")
        warning_count = sum(1 for a in self._active_alerts if a["severity"] == "warning")
        rollback_count = sum(
            1 for c in self._canaries.values() if c.get("status") == "rolled_back"
        )
        score -= 0.2 * critical_count
        score -= 0.05 * warning_count
        score -= 0.15 * rollback_count
        return round(max(0.0, min(1.0, score)), 3)

    def dashboard(self) -> dict[str, Any]:
        """Return a simple dashboard summary."""
        summary = self.tracer.summary()
        # Count both bus-level dead letters and Vera's explicit dead.letter.v1 events.
        explicit_dead_letters = summary.get("events_by_type", {}).get("dead.letter.v1", 0)
        bus_dead_letters = len(self.bus.dead_letters())
        return {
            "service": self.producer_tag,
            "subscribed_types": sorted(self._subscribed_types),
            "trace_summary": summary,
            "dead_letter_count": bus_dead_letters + explicit_dead_letters,
            "total_events_on_bus": self.bus.event_count(),
            "active_alerts": list(self._active_alerts),
            "canaries": dict(self._canaries),
            "health_score": self._health_score(),
        }
