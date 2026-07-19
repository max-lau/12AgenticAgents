from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Shipment(BaseModel):
    """Core business entity: a shipment in motion."""

    shipment_id: str
    cargo_class: Literal["standard", "perishable", "pharma", "hazardous", "high_value"]
    origin_port: str
    destination_port: str
    status: Literal["in_transit", "delayed", "rerouted", "delivered"]
    value_usd: float = Field(..., ge=0)
    priority_tier: Literal["low", "normal", "high", "critical"]
    customer_id: str
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Customer(BaseModel):
    """Core business entity: a Meridian customer."""

    customer_id: str
    name: str
    tier: Literal["bronze", "silver", "gold", "platinum"]
    preferences: dict = Field(default_factory=dict)
    escalation_contacts: list[dict[str, str]] = Field(default_factory=list)


class Incident(BaseModel):
    """Core business entity: a disruption or crisis."""

    incident_id: str
    severity: Literal["tier_1", "tier_2", "tier_3"]
    port_code: str
    status: Literal["open", "contained", "resolved"]
    affected_shipments: list[str] = Field(default_factory=list)
    opened_at: datetime
    closed_at: Optional[datetime] = None
