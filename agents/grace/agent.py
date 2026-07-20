"""Grace — The Diplomat.

Human-in-the-Loop Approval Agent: detects high-stakes and uncertain
decisions, pauses the workflow, packages evidence, and resumes only
after validated human input with a full audit trail.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import (
    ApprovalRequestedV1,
    ApprovalResolvedV1,
    FraudSuspectedV1,
    ReroutePlanV1,
    StrategyRecommendedV1,
)


class GraceAgent:
    """
    Grace is the ensemble's conscience. She never lets a high-stakes or
    suspicious decision proceed without a human in the loop.
    """

    def __init__(
        self,
        bus: EventBus,
        producer_tag: str = "grace.v1",
        auto_resolve: dict[str, str] | None = None,
    ) -> None:
        self.bus = bus
        self.producer_tag = producer_tag
        # For Stage 1 demos, auto-resolve specific request types.
        self.auto_resolve = auto_resolve or {}
        self._pending: dict[str, EventEnvelope] = {}
        self._audit: list[dict[str, Any]] = []
        self._stats = {"requests_raised": 0, "requests_resolved": 0}

    async def start(self) -> None:
        await self.bus.subscribe("fraud.suspected.v1", self._on_fraud)
        await self.bus.subscribe("reroute.plan.v1", self._on_plan)
        await self.bus.subscribe("strategy.recommended.v1", self._on_strategy)

    async def _on_fraud(self, envelope: EventEnvelope) -> None:
        fraud = FraudSuspectedV1(**envelope.payload)
        await self._request_approval(
            request_type="fraud_confirmation",
            stakes="critical",
            evidence=[
                {"key": "case_id", "value": fraud.case_id},
                {"key": "shipment_id", "value": fraud.shipment_id},
                {"key": "confidence", "value": str(fraud.confidence)},
                {"key": "reasoning", "value": str(fraud.reasoning)},
            ],
            options=[
                {"id": "approve", "label": "Confirm fraud and freeze request"},
                {"id": "reject", "value": "Reject finding and release request"},
                {"id": "escalate", "label": "Escalate to security team"},
            ],
            causation_id=envelope.event_id,
            correlation_id=envelope.correlation_id,
        )

    async def _on_plan(self, envelope: EventEnvelope) -> None:
        plan = ReroutePlanV1(**envelope.payload)
        stakes = "critical" if plan.estimated_cost_usd > 500_000 else "high"
        await self._request_approval(
            request_type="emergency_reroute",
            stakes=stakes,
            evidence=[
                {"key": "plan_id", "value": plan.plan_id},
                {"key": "incident_id", "value": plan.incident_id},
                {"key": "estimated_cost_usd", "value": str(plan.estimated_cost_usd)},
                {"key": "shipments", "value": str(len(plan.shipments))},
            ],
            options=[
                {"id": "approve", "label": "Approve emergency reroute"},
                {"id": "modify", "label": "Modify plan before approval"},
                {"id": "reject", "label": "Reject and await alternative"},
            ],
            causation_id=envelope.event_id,
            correlation_id=envelope.correlation_id,
        )

    async def _on_strategy(self, envelope: EventEnvelope) -> None:
        strategy = StrategyRecommendedV1(**envelope.payload)
        if strategy.confidence >= 0.8:
            return  # Confidence is high enough to proceed without human.
        await self._request_approval(
            request_type="strategy_review",
            stakes="medium",
            evidence=[
                {"key": "debate_id", "value": strategy.debate_id},
                {"key": "recommendation", "value": strategy.recommendation},
                {"key": "confidence", "value": str(strategy.confidence)},
                {"key": "minority_report", "value": strategy.minority_report or "None"},
            ],
            options=[
                {"id": "approve", "label": "Approve recommended strategy"},
                {"id": "override", "label": "Override with minority report"},
                {"id": "reject", "label": "Reject and rerun debate"},
            ],
            causation_id=envelope.event_id,
            correlation_id=envelope.correlation_id,
        )

    async def _request_approval(
        self,
        request_type: str,
        stakes: str,
        evidence: list[dict],
        options: list[dict],
        causation_id: str,
        correlation_id: str,
    ) -> None:
        request_id = f"APR-{uuid4().hex[:8].upper()}"
        payload = ApprovalRequestedV1(
            request_id=request_id,
            request_type=request_type,
            stakes=stakes,  # type: ignore[arg-type]
            evidence=evidence,
            options=options,
            requested_at=datetime.now(timezone.utc),
        )
        event = EventEnvelope(
            event_type="raw.approval.requested.v1",
            producer=self.producer_tag,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload.model_dump(),
        )
        await self.bus.publish(event)
        self._pending[request_id] = event
        self._stats["requests_raised"] += 1
        self._audit.append({"request_id": request_id, "event": "requested", "stakes": stakes})

        # Stage 1 demo: auto-resolve certain request types immediately.
        if request_type in self.auto_resolve:
            decision = self.auto_resolve[request_type]
            await self.resolve(request_id, decision, "demo_user", f"Auto-resolved for {request_type} demo")

    async def resolve(
        self,
        request_id: str,
        decision: str,
        decider: str,
        notes: str | None = None,
    ) -> None:
        """Resolve a pending approval request. Called by a human UI or demo."""
        if request_id not in self._pending:
            raise ValueError(f"Unknown approval request: {request_id}")

        original = self._pending.pop(request_id)
        payload = ApprovalResolvedV1(
            request_id=request_id,
            decision=decision,  # type: ignore[arg-type]
            decider=decider,
            notes=notes,
            resolved_at=datetime.now(timezone.utc),
        )
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.approval.resolved.v1",
                producer=self.producer_tag,
                correlation_id=original.correlation_id,
                causation_id=original.event_id,
                payload=payload.model_dump(),
            )
        )
        self._stats["requests_resolved"] += 1
        self._audit.append({"request_id": request_id, "event": "resolved", "decision": decision, "decider": decider})

    def pending_requests(self) -> list[str]:
        return list(self._pending.keys())

    def audit_trail(self) -> list[dict[str, Any]]:
        return list(self._audit)

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
