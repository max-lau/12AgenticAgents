"""Frank — The Archivist.

Open-source pattern curator: observes the ensemble's event log,
generalizes successful response recipes into named patterns, and
persists them to a local catalog that acts as the project's pattern repo.
"""

import json
import os
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import (
    CrisisResolvedV1,
    EvaluationCompleteV1,
    PatternCatalogedV1,
    PlaybookImprovedV1,
)


DEFAULT_CATALOG_PATH = "patterns/frank_catalog.json"


class FrankAgent:
    """
    Frank turns lived experience into reusable knowledge. After each
    resolved crisis, he replays the event thread, recognizes proven
    multi-agent recipes, and writes them to the open-source pattern repo.
    """

    def __init__(
        self,
        bus: EventBus,
        producer_tag: str = "frank.v1",
        catalog_path: str = DEFAULT_CATALOG_PATH,
    ) -> None:
        self.bus = bus
        self.producer_tag = producer_tag
        self.catalog_path = catalog_path
        self._catalog: list[dict[str, Any]] = []
        self._stats = {"patterns_cataloged": 0, "crises_observed": 0}
        self._loaded = False

    async def start(self) -> None:
        await self.bus.subscribe("crisis.resolved.v1", self._on_crisis_resolved)
        await self.bus.subscribe("evaluation.complete.v1", self._on_evaluation_complete)
        await self.bus.subscribe("playbook.improved.v1", self._on_playbook_improved)

    async def _on_crisis_resolved(self, envelope: EventEnvelope) -> None:
        resolved = CrisisResolvedV1(**envelope.payload)
        self._stats["crises_observed"] += 1
        await self._catalog_patterns(
            incident_id=resolved.incident_id,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
        )

    async def _on_evaluation_complete(self, envelope: EventEnvelope) -> None:
        # Evaluations are evidence, not standalone pattern triggers.
        pass

    async def _on_playbook_improved(self, envelope: EventEnvelope) -> None:
        # Playbook improvements are evidence, not standalone pattern triggers.
        pass

    async def _catalog_patterns(
        self,
        incident_id: str,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        """Replay the crisis thread and catalog any reusable patterns."""
        events = await self.bus.replay(correlation_id=correlation_id)
        event_types = [e.event_type for e in events]
        producers = {e.producer for e in events}

        patterns = self._recognize_patterns(events, event_types, producers)
        for pattern in patterns:
            await self._emit_pattern(
                incident_id=incident_id,
                pattern=pattern,
                correlation_id=correlation_id,
                causation_id=causation_id,
            )

    def _recognize_patterns(
        self,
        events: list[EventEnvelope],
        event_types: list[str],
        producers: set[str],
    ) -> list[dict[str, Any]]:
        """Recognize reusable multi-agent recipes from the event log."""
        recognized: list[dict[str, Any]] = []

        # Pattern 1: Idempotent crisis declaration.
        if "port.closure.v1" in event_types and "crisis.declared.v1" in event_types:
            closure_count = sum(1 for t in event_types if t == "port.closure.v1")
            declared_count = sum(1 for t in event_types if t == "crisis.declared.v1")
            if declared_count == 1 and closure_count > 1:
                recognized.append({
                    "pattern_name": "Idempotent Crisis Declaration",
                    "trigger_event_types": ["port.closure.v1"],
                    "participating_agents": ["sam", "vera"],
                    "problem_statement": (
                        "External systems send duplicate or noisy webhooks; "
                        "the ensemble must declare a crisis exactly once."
                    ),
                    "solution_summary": (
                        "Vera validates raw webhooks; Sam deduplicates by "
                        "authority reference and emits one canonical crisis event."
                    ),
                    "outcome_evidence": [
                        {"metric": "raw_port_closures", "value": str(closure_count)},
                        {"metric": "crises_declared", "value": str(declared_count)},
                    ],
                    "confidence": 0.95,
                })

        # Pattern 2: Human-in-the-loop fraud confirmation.
        if (
            "fraud.suspected.v1" in event_types
            and "approval.requested.v1" in event_types
            and "approval.resolved.v1" in event_types
        ):
            recognized.append({
                "pattern_name": "Human-in-the-Loop Fraud Confirmation",
                "trigger_event_types": ["fraud.suspected.v1"],
                "participating_agents": ["ray", "grace"],
                "problem_statement": (
                    "High-stakes fraud findings need accountable human approval "
                    "before enforcement action."
                ),
                "solution_summary": (
                    "Ray investigates and raises suspicion; Grace packages "
                    "evidence and options, then records the human decision."
                ),
                "outcome_evidence": [
                    {"metric": "approval_events", "value": "present"},
                    {"metric": "audit_trail", "value": "immutable"},
                ],
                "confidence": 0.92,
            })

        # Pattern 3: Multi-tool parallel orchestration.
        tool_count = sum(1 for t in event_types if t == "tool.invoked.v1")
        if tool_count >= 2 and "reroute.plan.v1" in event_types:
            recognized.append({
                "pattern_name": "Parallel Tool Orchestration",
                "trigger_event_types": ["crisis.declared.v1"],
                "participating_agents": ["duke"],
                "problem_statement": (
                    "A crisis requires coordinated action across multiple "
                    "external systems without sequential delay."
                ),
                "solution_summary": (
                    "Duke invokes carrier, customs, and warehouse tools in "
                    "parallel, resolves conflicts, and produces a unified plan."
                ),
                "outcome_evidence": [
                    {"metric": "tools_invoked", "value": str(tool_count)},
                    {"metric": "plan_generated", "value": "true"},
                ],
                "confidence": 0.9,
            })

        # Pattern 4: Cost-aware model routing.
        if "model.invoked.v1" in event_types:
            invocations = [e for e in events if e.event_type == "model.invoked.v1"]
            cheap_count = sum(1 for e in invocations if e.payload.get("model_tier") == "cheap")
            expensive_count = sum(1 for e in invocations if e.payload.get("model_tier") == "expensive")
            recognized.append({
                "pattern_name": "Cost-Aware Model Routing",
                "trigger_event_types": ["model.invoked.v1"],
                "participating_agents": ["penny"],
                "problem_statement": (
                    "LLM costs escalate when every task is routed to the most "
                    "powerful model."
                ),
                "solution_summary": (
                    "Penny classifies task complexity and routes simple work to "
                    "cheap models, escalating only when confidence is low."
                ),
                "outcome_evidence": [
                    {"metric": "cheap_invocations", "value": str(cheap_count)},
                    {"metric": "expensive_invocations", "value": str(expensive_count)},
                ],
                "confidence": 0.88,
            })

        # Pattern 5: Self-reflective post-incident review.
        if (
            "crisis.resolved.v1" in event_types
            and "evaluation.complete.v1" in event_types
            and "playbook.improved.v1" in event_types
        ):
            recognized.append({
                "pattern_name": "Self-Reflective Post-Incident Review",
                "trigger_event_types": ["crisis.resolved.v1"],
                "participating_agents": ["echo"],
                "problem_statement": (
                    "After a crisis, the ensemble must learn which dimensions "
                    "of the response were weak."
                ),
                "solution_summary": (
                    "Echo scores the response across cost, speed, recovery, and "
                    "fraud prevention, then prescribes playbook improvements."
                ),
                "outcome_evidence": [
                    {"metric": "evaluation_event", "value": "present"},
                    {"metric": "playbook_improvements", "value": "present"},
                ],
                "confidence": 0.91,
            })

        # Pattern 6: Canary-gated playbook improvement.
        if (
            "canary.started.v1" in event_types
            and "canary.completed.v1" in event_types
            and "playbook.improved.v1" in event_types
        ):
            canary_completed = next(
                (e for e in events if e.event_type == "canary.completed.v1"),
                None,
            )
            result = canary_completed.payload.get("result", "unknown") if canary_completed else "unknown"
            recognized.append({
                "pattern_name": "Canary-Gated Playbook Improvement",
                "trigger_event_types": ["canary.started.v1", "canary.completed.v1"],
                "participating_agents": ["iris", "echo"],
                "problem_statement": (
                    "Automated playbook changes must be validated safely before "
                    "wide rollout."
                ),
                "solution_summary": (
                    "Iris runs a small canary, measures treatment vs. control, "
                    "and rolls back on regression; Echo refines the playbook "
                    "based on the result."
                ),
                "outcome_evidence": [
                    {"metric": "canary_result", "value": result},
                    {"metric": "playbook_improved", "value": "true"},
                ],
                "confidence": 0.89,
            })

        return recognized

    async def _emit_pattern(
        self,
        incident_id: str,
        pattern: dict[str, Any],
        correlation_id: str,
        causation_id: str,
    ) -> None:
        pattern_id = f"PAT-{uuid4().hex[:8].upper()}"
        payload = PatternCatalogedV1(
            pattern_id=pattern_id,
            pattern_name=pattern["pattern_name"],
            trigger_event_types=pattern["trigger_event_types"],
            participating_agents=pattern["participating_agents"],
            problem_statement=pattern["problem_statement"],
            solution_summary=pattern["solution_summary"],
            outcome_evidence=pattern["outcome_evidence"],
            confidence=pattern["confidence"],
            cataloged_at=datetime.now(timezone.utc),
        )
        event = EventEnvelope(
            event_type="raw.pattern.cataloged.v1",
            producer=self.producer_tag,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload.model_dump(),
        )
        await self.bus.publish(event)

        entry = {
            "pattern_id": pattern_id,
            "incident_id": incident_id,
            **pattern,
            "cataloged_at": payload.cataloged_at.isoformat(),
        }
        self._catalog.append(entry)
        self._persist_catalog()
        self._stats["patterns_cataloged"] += 1

    def _persist_catalog(self) -> None:
        """Write the catalog to disk as the open-source pattern repo."""
        os.makedirs(os.path.dirname(self.catalog_path) or ".", exist_ok=True)
        with open(self.catalog_path, "w", encoding="utf-8") as f:
            json.dump(self._catalog, f, indent=2, default=str)

    def _load_catalog(self) -> list[dict[str, Any]]:
        if self._loaded:
            return self._catalog
        if os.path.exists(self.catalog_path):
            with open(self.catalog_path, "r", encoding="utf-8") as f:
                self._catalog = json.load(f)
        self._loaded = True
        return self._catalog

    def catalog(self) -> list[dict[str, Any]]:
        return list(self._load_catalog())

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
