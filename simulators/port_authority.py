"""Port Authority simulator: emits closure webhooks for the crisis performance."""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import PortClosureV1


class PortAuthoritySimulator:
    """
    Simulates the external port authority system.

    Produces realistic closure notices plus adversarial variants:
    - duplicates (same event_id / reference)
    - malformed payloads (missing fields, bad types)
    """

    def __init__(self, port_code: str = "USLAX") -> None:
        self.port_code = port_code
        self._references: set[str] = set()

    def generate_closure(
        self,
        duration_hours: int = 72,
        reason: str = "Unplanned labor action",
        authority_reference: str | None = None,
    ) -> EventEnvelope:
        ref = authority_reference or f"PA-{uuid4().hex[:12].upper()}"
        self._references.add(ref)
        payload = PortClosureV1(
            port_code=self.port_code,
            closure_reason=reason,
            estimated_duration_hours=duration_hours,
            announced_at=datetime.now(timezone.utc),
            authority_reference=ref,
        )
        return EventEnvelope(
            event_type="raw.port.closure.v1",
            producer="simulator.port_authority",
            correlation_id=f"incident-{ref}",
            payload=payload.model_dump(),
            cost_meta={"estimated_usd": 0.0, "model": "simulator"},
        )

    def generate_duplicate(self, original: EventEnvelope) -> EventEnvelope:
        """Return an event with the same business reference but a new event_id."""
        return original.model_copy(update={"event_id": str(uuid4())})

    def generate_malformed(self) -> EventEnvelope:
        """Return a deliberately invalid closure event."""
        return EventEnvelope(
            event_type="raw.port.closure.v1",
            producer="simulator.port_authority",
            correlation_id=f"incident-malformed-{uuid4().hex[:8]}",
            payload={
                "port_code": "X",  # too short
                "closure_reason": "",  # empty
                "estimated_duration_hours": 9999,  # out of range
                "announced_at": "not-a-date",  # wrong type
                "authority_reference": "",
            },
        )


def simulate_port_closure_burst(
    port_code: str = "USLAX",
    include_duplicate: bool = True,
    include_malformed: bool = True,
) -> list[EventEnvelope]:
    """Produce a realistic burst of port-authority messages."""
    sim = PortAuthoritySimulator(port_code=port_code)
    original = sim.generate_closure()
    burst: list[EventEnvelope] = [original]
    if include_duplicate:
        burst.append(sim.generate_duplicate(original))
        burst.append(sim.generate_duplicate(original))
    if include_malformed:
        burst.append(sim.generate_malformed())
    return burst
