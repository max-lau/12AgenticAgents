"""Contract registry: maps event_type names to Pydantic models."""

from typing import Any, Type

from pydantic import BaseModel

from shared.contracts.events import (
    AlertTriggeredV1,
    ApprovalRequestedV1,
    ApprovalResolvedV1,
    CanaryCompletedV1,
    CanaryStartedV1,
    CrisisDeclaredV1,
    CrisisResolvedV1,
    CustomerQueryV1,
    CustomerResponseV1,
    DeadLetterV1,
    EvaluationCompleteV1,
    FraudSuspectedV1,
    InvestigationCompleteV1,
    MemoryStoredV1,
    ModelInvokedV1,
    PatternCatalogedV1,
    PlaybookImprovedV1,
    PortClosureV1,
    ReroutePlanV1,
    StrategyRecommendedV1,
    ToolInvokedV1,
    ValidationFailedV1,
)

# Central registry of all event schemas. New versions are added here, never mutated.
EVENT_REGISTRY: dict[str, Type[BaseModel]] = {
    "port.closure.v1": PortClosureV1,
    "crisis.declared.v1": CrisisDeclaredV1,
    "validation.failed.v1": ValidationFailedV1,
    "dead.letter.v1": DeadLetterV1,
    "customer.query.v1": CustomerQueryV1,
    "customer.response.v1": CustomerResponseV1,
    "memory.stored.v1": MemoryStoredV1,
    "model.invoked.v1": ModelInvokedV1,
    "fraud.suspected.v1": FraudSuspectedV1,
    "investigation.complete.v1": InvestigationCompleteV1,
    "tool.invoked.v1": ToolInvokedV1,
    "reroute.plan.v1": ReroutePlanV1,
    "strategy.recommended.v1": StrategyRecommendedV1,
    "approval.requested.v1": ApprovalRequestedV1,
    "approval.resolved.v1": ApprovalResolvedV1,
    "crisis.resolved.v1": CrisisResolvedV1,
    "evaluation.complete.v1": EvaluationCompleteV1,
    "playbook.improved.v1": PlaybookImprovedV1,
    "alert.triggered.v1": AlertTriggeredV1,
    "canary.started.v1": CanaryStartedV1,
    "canary.completed.v1": CanaryCompletedV1,
    "pattern.cataloged.v1": PatternCatalogedV1,
}


def get_schema(event_type: str) -> Type[BaseModel] | None:
    """Return the Pydantic schema for a registered event type, or None."""
    return EVENT_REGISTRY.get(event_type)


def validate_payload(event_type: str, payload: dict[str, Any]) -> BaseModel:
    """Validate a raw payload dict against the registered schema."""
    schema_cls = get_schema(event_type)
    if schema_cls is None:
        raise ValueError(f"Unregistered event_type: {event_type}")
    return schema_cls(**payload)


def register_schema(event_type: str, schema_cls: Type[BaseModel]) -> None:
    """Register a new event schema. Used by agents that introduce new event types."""
    if event_type in EVENT_REGISTRY:
        raise ValueError(f"Schema already registered for {event_type}")
    EVENT_REGISTRY[event_type] = schema_cls
