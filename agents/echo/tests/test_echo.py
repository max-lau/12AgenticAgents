"""Unit tests for Echo — The Mirror."""

import asyncio
from datetime import datetime, timezone

from agents.echo import EchoAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisResolvedV1


def test_echo_emits_evaluation_on_crisis_resolved() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        echo = EchoAgent(bus=bus)
        await echo.start()

        resolved = CrisisResolvedV1(
            incident_id="INC-ECHO-001",
            resolution_summary="Port reopened, shipments rerouted.",
            shipments_saved=1500,
            hours_automated=24,
            fraud_loss_prevented_usd=500_000.0,
            ai_cost_usd=1_200.0,
            resolved_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.resolved.v1",
                producer="test",
                correlation_id="thread-echo",
                payload=resolved.model_dump(),
            )
        )

        evaluations = await bus.replay(event_type="raw.evaluation.complete.v1")
        assert len(evaluations) == 1
        payload = evaluations[0].payload
        assert payload["incident_id"] == "INC-ECHO-001"
        assert 0.0 <= payload["overall_score"] <= 1.0
        assert "response_time" in payload["scores"]

    asyncio.run(_run())


def test_echo_emits_playbook_improvement_for_low_scores() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        echo = EchoAgent(bus=bus)
        await echo.start()

        resolved = CrisisResolvedV1(
            incident_id="INC-ECHO-002",
            resolution_summary="Slow, expensive response.",
            shipments_saved=100,
            hours_automated=200,
            fraud_loss_prevented_usd=1_000.0,
            ai_cost_usd=50_000.0,
            resolved_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.resolved.v1",
                producer="test",
                correlation_id="thread-echo",
                payload=resolved.model_dump(),
            )
        )

        improvements = await bus.replay(event_type="raw.playbook.improved.v1")
        assert len(improvements) >= 1
        payload = improvements[0].payload
        assert payload["target_agent"] in {"duke", "penny", "ray", "simon"}
        assert payload["original_constraint"]
        assert payload["improved_constraint"]

    asyncio.run(_run())


def test_echo_responds_to_rolled_back_canary() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        echo = EchoAgent(bus=bus)
        await echo.start()

        await bus.publish(
            EventEnvelope(
                event_type="canary.completed.v1",
                producer="test",
                correlation_id="thread-canary",
                payload={
                    "canary_id": "CAN-001",
                    "improvement_id": "IMP-001",
                    "result": "rolled_back",
                    "treatment_metrics": {"error_rate": 0.12},
                    "control_metrics": {"error_rate": 0.02},
                    "reason": "Error rate exceeded threshold",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        )

        evaluations = await bus.replay(event_type="raw.evaluation.complete.v1")
        assert len(evaluations) == 1
        improvements = await bus.replay(event_type="raw.playbook.improved.v1")
        assert len(improvements) == 1
        assert improvements[0].payload["target_agent"] == "iris"

    asyncio.run(_run())
