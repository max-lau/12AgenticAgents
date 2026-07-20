"""Echo — The Mirror.

Self-reflective evaluation agent: observes the ensemble's outputs,
scores crisis responses, and proposes playbook improvements.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import (
    CanaryCompletedV1,
    CrisisResolvedV1,
    EvaluationCompleteV1,
    PlaybookImprovedV1,
)


class EchoAgent:
    """
    Echo turns outcomes into learning. After a crisis resolves or a
    canary finishes, it evaluates the thread and emits concrete
    improvement recommendations for the agents involved.
    """

    def __init__(
        self,
        bus: EventBus,
        producer_tag: str = "echo.v1",
        score_threshold: float = 0.7,
    ) -> None:
        self.bus = bus
        self.producer_tag = producer_tag
        self.score_threshold = score_threshold
        self._evaluations: list[dict[str, Any]] = []
        self._improvements: list[dict[str, Any]] = []
        self._stats = {"evaluations": 0, "improvements": 0}

    async def start(self) -> None:
        await self.bus.subscribe("crisis.resolved.v1", self._on_crisis_resolved)
        await self.bus.subscribe("canary.completed.v1", self._on_canary_completed)

    async def _on_crisis_resolved(self, envelope: EventEnvelope) -> None:
        resolved = CrisisResolvedV1(**envelope.payload)
        incident_id = resolved.incident_id

        scores = self._score_crisis(incident_id, resolved)
        overall = round(sum(scores.values()) / len(scores), 3) if scores else 0.0

        await self._emit_evaluation(
            incident_id=incident_id,
            scores=scores,
            overall=overall,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
        )

        if overall < self.score_threshold:
            improvements = self._derive_improvements(scores)
            for improvement in improvements:
                await self._emit_playbook_improvement(
                    incident_id=incident_id,
                    improvement=improvement,
                    correlation_id=envelope.correlation_id,
                    causation_id=envelope.event_id,
                )

    async def _on_canary_completed(self, envelope: EventEnvelope) -> None:
        canary = CanaryCompletedV1(**envelope.payload)
        # If a canary rolls back, Echo evaluates the underlying improvement
        # as ineffective and emits a targeted recommendation.
        if canary.result != "rolled_back":
            return

        await self._emit_evaluation(
            incident_id=canary.improvement_id,
            scores={
                "canary_success": 0.0,
                "rollback_speed": 1.0,
                "safety_margin": 1.0,
            },
            overall=0.67,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
        )

        await self._emit_playbook_improvement(
            incident_id=canary.improvement_id,
            improvement={
                "target_agent": "iris",
                "original_constraint": (
                    f"Improvement {canary.improvement_id} was rolled back after canary."
                ),
                "improved_constraint": (
                    "Tighten canary gating thresholds and increase control group size "
                    "before promoting future changes."
                ),
                "expected_impact": (
                    "Reduce rollback frequency by catching regressions earlier in canary."
                ),
            },
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
        )

    def _score_crisis(
        self,
        incident_id: str,
        resolved: CrisisResolvedV1,
    ) -> dict[str, float]:
        """Compute normalized scores from the resolved crisis payload."""
        # Lower automated hours and cost, while saving shipments and preventing
        # fraud losses, are all signs of a strong response.
        response_time_score = min(1.0, max(0.0, 1.0 - (resolved.hours_automated / 100.0)))
        cost_score = min(1.0, max(0.0, 1.0 - (resolved.ai_cost_usd / 10_000.0)))
        shipment_score = min(1.0, max(0.0, resolved.shipments_saved / 2_000.0))
        fraud_score = min(1.0, max(0.0, resolved.fraud_loss_prevented_usd / 1_000_000.0))

        return {
            "response_time": round(response_time_score, 3),
            "cost_efficiency": round(cost_score, 3),
            "shipment_recovery": round(shipment_score, 3),
            "fraud_prevention": round(fraud_score, 3),
        }

    def _derive_improvements(self, scores: dict[str, float]) -> list[dict[str, Any]]:
        """Suggest playbook improvements for any dimension below threshold."""
        suggestions: list[dict[str, Any]] = []
        if scores.get("response_time", 1.0) < self.score_threshold:
            suggestions.append({
                "target_agent": "duke",
                "original_constraint": "Tool orchestration may run sequentially or retry slowly.",
                "improved_constraint": (
                    "Parallelize independent tool calls and cap retry latency with "
                    "exponential backoff."
                ),
                "expected_impact": "Reduce automated response time during crises.",
            })
        if scores.get("cost_efficiency", 1.0) < self.score_threshold:
            suggestions.append({
                "target_agent": "penny",
                "original_constraint": "Model router may default to expensive models.",
                "improved_constraint": (
                    "Expand cheap-model routing rules for summarization and "
                    "classification subtasks."
                ),
                "expected_impact": "Lower AI inference cost per crisis without sacrificing accuracy.",
            })
        if scores.get("fraud_prevention", 1.0) < self.score_threshold:
            suggestions.append({
                "target_agent": "ray",
                "original_constraint": "Fraud investigation may stop early on ambiguous evidence.",
                "improved_constraint": (
                    "Add an explicit evidence-gathering step before verdict when "
                    "confidence is between 0.6 and 0.8."
                ),
                "expected_impact": "Increase fraud loss prevented per incident.",
            })
        if scores.get("shipment_recovery", 1.0) < self.score_threshold:
            suggestions.append({
                "target_agent": "simon",
                "original_constraint": "Debate recommendations may not prioritize shipment recovery.",
                "improved_constraint": (
                    "Add shipment_recovery as an explicit scoring dimension in the "
                    "war-room debate."
                ),
                "expected_impact": "Recover more shipments per crisis.",
            })
        return suggestions

    async def _emit_evaluation(
        self,
        incident_id: str,
        scores: dict[str, float],
        overall: float,
        correlation_id: str,
        causation_id: str | None,
    ) -> None:
        evaluation_id = f"EVA-{uuid4().hex[:8].upper()}"
        payload = EvaluationCompleteV1(
            evaluation_id=evaluation_id,
            incident_id=incident_id,
            scores=scores,
            findings=[
                {"dimension": k, "score": str(v)}
                for k, v in scores.items()
            ],
            overall_score=overall,
            completed_at=datetime.now(timezone.utc),
        )
        event = EventEnvelope(
            event_type="raw.evaluation.complete.v1",
            producer=self.producer_tag,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload.model_dump(),
        )
        await self.bus.publish(event)
        self._evaluations.append({
            "evaluation_id": evaluation_id,
            "incident_id": incident_id,
            "overall_score": overall,
        })
        self._stats["evaluations"] += 1

    async def _emit_playbook_improvement(
        self,
        incident_id: str,
        improvement: dict[str, Any],
        correlation_id: str,
        causation_id: str | None,
    ) -> None:
        improvement_id = f"IMP-{uuid4().hex[:8].upper()}"
        payload = PlaybookImprovedV1(
            improvement_id=improvement_id,
            target_agent=improvement["target_agent"],
            original_constraint=improvement["original_constraint"],
            improved_constraint=improvement["improved_constraint"],
            expected_impact=improvement["expected_impact"],
            generated_at=datetime.now(timezone.utc),
        )
        event = EventEnvelope(
            event_type="raw.playbook.improved.v1",
            producer=self.producer_tag,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload.model_dump(),
        )
        await self.bus.publish(event)
        self._improvements.append({
            "improvement_id": improvement_id,
            "incident_id": incident_id,
            **improvement,
        })
        self._stats["improvements"] += 1

    def evaluations(self) -> list[dict[str, Any]]:
        return list(self._evaluations)

    def improvements(self) -> list[dict[str, Any]]:
        return list(self._improvements)

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
