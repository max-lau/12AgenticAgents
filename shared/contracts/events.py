from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class PortClosureV1(BaseModel):
    """Payload for port.closure.v1 events emitted by the port-authority simulator."""

    event_schema_version: Literal["1.0"] = "1.0"
    port_code: str = Field(..., min_length=3, max_length=10)
    closure_reason: str = Field(..., min_length=1)
    estimated_duration_hours: int = Field(..., ge=1, le=336)
    announced_at: datetime
    authority_reference: str = Field(..., min_length=1)


class CrisisDeclaredV1(BaseModel):
    """Payload for crisis.declared.v1 events emitted by Sam."""

    event_schema_version: Literal["1.0"] = "1.0"
    incident_id: str
    severity: Literal["tier_1", "tier_2", "tier_3"]
    port_code: str
    estimated_duration_hours: int = Field(..., ge=1, le=336)
    affected_shipment_count: Optional[int] = Field(default=None, ge=0)
    declared_at: datetime


class ValidationFailedV1(BaseModel):
    """Payload for validation.failed.v1 events emitted by Vera."""

    event_schema_version: Literal["1.0"] = "1.0"
    original_event_id: str
    original_event_type: str
    attempt_number: int = Field(..., ge=1)
    max_attempts: int
    errors: list[dict[str, str]]
    raw_payload: dict


class DeadLetterV1(BaseModel):
    """Payload for dead.letter.v1 events when Vera gives up on an event."""

    event_schema_version: Literal["1.0"] = "1.0"
    original_event_id: str
    original_event_type: str
    failure_reason: str
    final_errors: list[dict[str, str]]
    raw_payload: dict


class CustomerQueryV1(BaseModel):
    """Payload for customer.query.v1 events."""

    event_schema_version: Literal["1.0"] = "1.0"
    query_id: str
    customer_id: str
    channel: Literal["chat", "email", "phone", "portal"]
    question: str = Field(..., min_length=1)
    asked_at: datetime


class CustomerResponseV1(BaseModel):
    """Payload for customer.response.v1 events emitted by Paige."""

    event_schema_version: Literal["1.0"] = "1.0"
    query_id: str
    customer_id: str
    answer: str
    citations: list[dict[str, str]]
    confidence: float = Field(..., ge=0.0, le=1.0)
    fallback_to_human: bool = False
    generated_at: datetime


class MemoryStoredV1(BaseModel):
    """Payload for memory.stored.v1 events emitted by Ellie."""

    event_schema_version: Literal["1.0"] = "1.0"
    customer_id: str
    memory_id: str
    channel: str
    summary: str
    stored_at: datetime


class ModelInvokedV1(BaseModel):
    """Payload for model.invoked.v1 events emitted by Penny."""

    event_schema_version: Literal["1.0"] = "1.0"
    task_id: str
    task_type: str
    model_tier: Literal["cheap", "expensive"]
    input_tokens: int
    output_tokens: int
    estimated_usd: float
    latency_ms: float
    invoked_at: datetime
