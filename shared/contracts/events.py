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


class FraudSuspectedV1(BaseModel):
    """Payload for fraud.suspected.v1 events emitted by Ray."""

    event_schema_version: Literal["1.0"] = "1.0"
    case_id: str
    shipment_id: str
    suspicious_request_id: str
    reasoning: list[dict[str, str]]
    confidence: float = Field(..., ge=0.0, le=1.0)
    detected_at: datetime


class InvestigationCompleteV1(BaseModel):
    """Payload for investigation.complete.v1 events emitted by Ray."""

    event_schema_version: Literal["1.0"] = "1.0"
    case_id: str
    shipment_id: str
    verdict: Literal["fraud", "legitimate", "inconclusive"]
    reasoning: list[dict[str, str]]
    confidence: float = Field(..., ge=0.0, le=1.0)
    completed_at: datetime


class ToolInvokedV1(BaseModel):
    """Payload for tool.invoked.v1 events emitted by Duke."""

    event_schema_version: Literal["1.0"] = "1.0"
    invocation_id: str
    tool_name: str
    agent: str
    input: dict
    output: dict
    latency_ms: float
    invoked_at: datetime


class ReroutePlanV1(BaseModel):
    """Payload for reroute.plan.v1 events emitted by Duke."""

    event_schema_version: Literal["1.0"] = "1.0"
    plan_id: str
    incident_id: str
    shipments: list[dict]
    estimated_cost_usd: float
    estimated_time_hours: float
    approved: bool = False
    generated_at: datetime


class StrategyRecommendedV1(BaseModel):
    """Payload for strategy.recommended.v1 events emitted by Simon."""

    event_schema_version: Literal["1.0"] = "1.0"
    debate_id: str
    incident_id: str
    recommendation: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    minority_report: Optional[str] = None
    generated_at: datetime


class ApprovalRequestedV1(BaseModel):
    """Payload for approval.requested.v1 events emitted by Grace."""

    event_schema_version: Literal["1.0"] = "1.0"
    request_id: str
    request_type: str
    stakes: Literal["low", "medium", "high", "critical"]
    evidence: list[dict]
    options: list[dict]
    deadline: Optional[datetime] = None
    requested_at: datetime


class ApprovalResolvedV1(BaseModel):
    """Payload for approval.resolved.v1 events emitted by Grace."""

    event_schema_version: Literal["1.0"] = "1.0"
    request_id: str
    decision: Literal["approved", "rejected", "modified"]
    decider: str
    notes: Optional[str] = None
    resolved_at: datetime


class CrisisResolvedV1(BaseModel):
    """Payload for crisis.resolved.v1 events."""

    event_schema_version: Literal["1.0"] = "1.0"
    incident_id: str
    resolution_summary: str
    shipments_saved: int
    hours_automated: int
    fraud_loss_prevented_usd: float
    ai_cost_usd: float
    resolved_at: datetime


class EvaluationCompleteV1(BaseModel):
    """Payload for evaluation.complete.v1 events emitted by Echo."""

    event_schema_version: Literal["1.0"] = "1.0"
    evaluation_id: str
    incident_id: str
    scores: dict[str, float]
    findings: list[dict[str, str]]
    overall_score: float = Field(..., ge=0.0, le=1.0)
    completed_at: datetime


class PlaybookImprovedV1(BaseModel):
    """Payload for playbook.improved.v1 events emitted by Echo."""

    event_schema_version: Literal["1.0"] = "1.0"
    improvement_id: str
    target_agent: str
    original_constraint: str
    improved_constraint: str
    expected_impact: str
    generated_at: datetime


class AlertTriggeredV1(BaseModel):
    """Payload for alert.triggered.v1 events emitted by Iris."""

    event_schema_version: Literal["1.0"] = "1.0"
    alert_id: str
    alert_type: str
    severity: Literal["info", "warning", "critical"]
    message: str
    source_event_id: Optional[str] = None
    triggered_at: datetime


class CanaryStartedV1(BaseModel):
    """Payload for canary.started.v1 events emitted by Iris."""

    event_schema_version: Literal["1.0"] = "1.0"
    canary_id: str
    improvement_id: str
    traffic_percent: float = Field(..., ge=0.0, le=100.0)
    control_group_percent: float = Field(..., ge=0.0, le=100.0)
    started_at: datetime


class CanaryCompletedV1(BaseModel):
    """Payload for canary.completed.v1 events emitted by Iris."""

    event_schema_version: Literal["1.0"] = "1.0"
    canary_id: str
    improvement_id: str
    result: Literal["promoted", "rolled_back"]
    treatment_metrics: dict[str, float]
    control_metrics: dict[str, float]
    reason: str
    completed_at: datetime


class PatternCatalogedV1(BaseModel):
    """Payload for pattern.cataloged.v1 events emitted by Frank."""

    event_schema_version: Literal["1.0"] = "1.0"
    pattern_id: str
    pattern_name: str
    trigger_event_types: list[str]
    participating_agents: list[str]
    problem_statement: str
    solution_summary: str
    outcome_evidence: list[dict[str, str]]
    confidence: float = Field(..., ge=0.0, le=1.0)
    cataloged_at: datetime
