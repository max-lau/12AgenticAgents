"""Integration tests for the Sprint 4 Echo + mature Iris flow."""

import asyncio
from datetime import datetime, timezone

from agents.duke import DukeAgent
from agents.echo import EchoAgent
from agents.grace import GraceAgent
from agents.iris import IrisAgent
from agents.ray import RayAgent
from agents.sam import SamAgent
from agents.simon import SimonAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import (
    CanaryCompletedV1,
    CanaryStartedV1,
    CrisisDeclaredV1,
    CrisisResolvedV1,
)
from shared.observability.tracer import Tracer


def test_sprint4_echo_evaluates_resolved_crisis() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        sam = SamAgent(bus=bus)
        ray = RayAgent(bus=bus)
        duke = DukeAgent(bus=bus)
        simon = SimonAgent(bus=bus)
        grace = GraceAgent(
            bus=bus,
            auto_resolve={
                "fraud_confirmation": "approved",
                "emergency_reroute": "approved",
            },
        )
        echo = EchoAgent(bus=bus, score_threshold=0.8)
        iris = IrisAgent(bus=bus, tracer=Tracer(service_name="iris-sprint4"))

        for agent in [vera, sam, ray, duke, simon, grace, echo, iris]:
            await agent.start()

        crisis = CrisisDeclaredV1(
            incident_id="INC-SPRINT4-001",
            severity="tier_1",
            port_code="USLAX",
            estimated_duration_hours=72,
            affected_shipment_count=1800,
            declared_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.declared.v1",
                producer="test",
                correlation_id="thread-sprint4",
                payload=crisis.model_dump(),
            )
        )

        # Resolve the crisis so Echo can evaluate the ensemble response.
        resolved = CrisisResolvedV1(
            incident_id="INC-SPRINT4-001",
            resolution_summary="Rerouted and resolved.",
            shipments_saved=1500,
            hours_automated=20,
            fraud_loss_prevented_usd=800_000.0,
            ai_cost_usd=3_000.0,
            resolved_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.resolved.v1",
                producer="test",
                correlation_id="thread-sprint4",
                payload=resolved.model_dump(),
            )
        )

        evaluations = await bus.replay(event_type="evaluation.complete.v1")
        assert len(evaluations) == 1
        assert evaluations[0].payload["incident_id"] == "INC-SPRINT4-001"
        assert 0.0 <= evaluations[0].payload["overall_score"] <= 1.0

        improvements = await bus.replay(event_type="playbook.improved.v1")
        assert len(improvements) >= 1

    asyncio.run(_run())


def test_sprint4_iris_alerts_on_canary_rollback() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-sprint4")
        iris = IrisAgent(bus=bus, tracer=tracer)
        await iris.start()

        await bus.publish(
            EventEnvelope(
                event_type="canary.started.v1",
                producer="test",
                correlation_id="thread-canary",
                payload=CanaryStartedV1(
                    canary_id="CAN-S4-001",
                    improvement_id="IMP-S4-001",
                    traffic_percent=10.0,
                    control_group_percent=10.0,
                    started_at=datetime.now(timezone.utc),
                ).model_dump(),
            )
        )

        await bus.publish(
            EventEnvelope(
                event_type="canary.completed.v1",
                producer="test",
                correlation_id="thread-canary",
                payload=CanaryCompletedV1(
                    canary_id="CAN-S4-001",
                    improvement_id="IMP-S4-001",
                    result="rolled_back",
                    treatment_metrics={"error_rate": 0.12},
                    control_metrics={"error_rate": 0.02},
                    reason="Error rate exceeded threshold",
                    completed_at=datetime.now(timezone.utc),
                ).model_dump(),
            )
        )

        alerts = await bus.replay(event_type="raw.alert.triggered.v1")
        rollback_alerts = [a for a in alerts if a.payload["alert_type"] == "canary_rollback"]
        assert len(rollback_alerts) == 1
        assert rollback_alerts[0].payload["severity"] == "critical"

    asyncio.run(_run())
