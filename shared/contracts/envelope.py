from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class CostMeta(BaseModel):
    """Cost and usage metadata attached to an event by its producer."""

    input_tokens: int = 0
    output_tokens: int = 0
    model: Optional[str] = None
    estimated_usd: float = 0.0


class EventEnvelope(BaseModel):
    """
    Universal envelope for every event on the bus.

    This single envelope makes idempotency, audit replay, and distributed
    tracing possible across all twelve independent agents.
    """

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str = Field(
        ...,
        description="Registered, versioned type name, e.g. 'crisis.declared.v1'.",
    )
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    producer: str = Field(..., description="Agent name and version that emitted the event.")
    correlation_id: str = Field(
        ...,
        description="Business thread this event belongs to, e.g. a shipment or incident.",
    )
    causation_id: Optional[str] = Field(
        default=None,
        description="event_id of the event that directly caused this one.",
    )
    payload: dict[str, Any] = Field(..., description="Typed body validated against event schema.")
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    cost_meta: CostMeta = Field(default_factory=CostMeta)

    def as_trace_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
