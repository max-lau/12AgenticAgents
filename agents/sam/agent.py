"""Sam — The First Responder.

Event-Triggered Automation Agent: listens for external events,
authenticates/validates them, ensures idempotency, executes the
trigger playbook, and declares a crisis exactly once.
"""

from datetime import datetime, timezone
from typing import Any

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisDeclaredV1, PortClosureV1
from simulators.erp import ERPSimulator


class SamAgent:
    """
    Sam receives port-closure events from the outside world,
    deduplicates them, snapshots affected shipments, and declares
    the crisis by publishing crisis.declared.v1.
    """

    def __init__(
        self,
        bus: EventBus,
        erp: ERPSimulator | None = None,
        producer_tag: str = "sam.v1",
    ) -> None:
        self.bus = bus
        self.erp = erp or ERPSimulator()
        self.producer_tag = producer_tag
        self._seen_references: set[str] = set()
        self._declared_incident_ids: dict[str, str] = {}
        self._stats = {"webhooks_received": 0, "crises_declared": 0, "duplicates_dropped": 0}

    async def start(self) -> None:
        """Subscribe to validated port-closure events from Vera."""
        await self.bus.subscribe("port.closure.v1", self._on_port_closure)

    async def _on_port_closure(self, envelope: EventEnvelope) -> None:
        self._stats["webhooks_received"] += 1
        payload = PortClosureV1(**envelope.payload)

        # Idempotency: same authority reference must produce exactly one crisis.
        if payload.authority_reference in self._seen_references:
            self._stats["duplicates_dropped"] += 1
            return
        self._seen_references.add(payload.authority_reference)

        # Determine severity by duration and affected volume.
        severity = self._classify_severity(payload.estimated_duration_hours)
        affected_count = self.erp.count_affected(payload.port_code)
        incident_id = f"INC-{payload.port_code}-{payload.authority_reference[-6:]}"

        crisis_payload = CrisisDeclaredV1(
            incident_id=incident_id,
            severity=severity,
            port_code=payload.port_code,
            estimated_duration_hours=payload.estimated_duration_hours,
            affected_shipment_count=affected_count,
            declared_at=datetime.now(timezone.utc),
        )

        crisis_event = EventEnvelope(
            event_type="raw.crisis.declared.v1",
            producer=self.producer_tag,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
            payload=crisis_payload.model_dump(),
            cost_meta={"estimated_usd": 0.0, "model": "rule_engine"},
        )
        await self.bus.publish(crisis_event)
        self._stats["crises_declared"] += 1
        self._declared_incident_ids[payload.authority_reference] = incident_id

    @staticmethod
    def _classify_severity(duration_hours: int) -> str:
        if duration_hours >= 48:
            return "tier_1"
        if duration_hours >= 24:
            return "tier_2"
        return "tier_3"

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
