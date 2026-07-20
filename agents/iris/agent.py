"""Iris — The Watchtower.

Production Agent with Observability: traces every event, builds a
live dashboard, and supports end-to-end replay by correlation_id.
"""

from datetime import datetime, timezone
from typing import Any

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.observability.tracer import Tracer, get_tracer


class IrisAgent:
    """
    Iris subscribes to every event type and records a structured trace.
    In Stage 1 this is a local tracer; in Stage 2 it forwards to
    LangSmith/Arize.
    """

    def __init__(
        self,
        bus: EventBus,
        tracer: Tracer | None = None,
        producer_tag: str = "iris.v1",
    ) -> None:
        self.bus = bus
        self.tracer = tracer or get_tracer()
        self.producer_tag = producer_tag
        self._subscribed_types: set[str] = set()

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
        }
