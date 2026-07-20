"""Unit tests for Iris — The Watchtower."""

import asyncio
from datetime import datetime, timezone

from agents.iris import IrisAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.observability.tracer import Tracer


def test_iris_traces_all_subscribed_events() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-test")
        iris = IrisAgent(bus=bus, tracer=tracer)
        await iris.start()

        await bus.publish(
            EventEnvelope(
                event_type="crisis.declared.v1",
                producer="test",
                correlation_id="c1",
                payload={"incident_id": "i1"},
            )
        )

        dashboard = iris.dashboard()
        assert dashboard["total_events_on_bus"] == 1
        assert dashboard["trace_summary"]["total_events"] == 1

    asyncio.run(_run())


def test_iris_emits_critical_alert_on_canary_rollback() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-test")
        iris = IrisAgent(bus=bus, tracer=tracer)
        await iris.start()

        await bus.publish(
            EventEnvelope(
                event_type="canary.started.v1",
                producer="test",
                correlation_id="c-canary",
                payload={
                    "canary_id": "CAN-001",
                    "improvement_id": "IMP-001",
                    "traffic_percent": 10.0,
                    "control_group_percent": 10.0,
                    "started_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        )

        await bus.publish(
            EventEnvelope(
                event_type="canary.completed.v1",
                producer="test",
                correlation_id="c-canary",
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

        alerts = await bus.replay(event_type="raw.alert.triggered.v1")
        assert len(alerts) >= 1
        rollback_alerts = [a for a in alerts if a.payload["alert_type"] == "canary_rollback"]
        assert len(rollback_alerts) == 1
        assert rollback_alerts[0].payload["severity"] == "critical"

        dashboard = iris.dashboard()
        assert dashboard["health_score"] < 1.0

    asyncio.run(_run())


def test_iris_tracks_canary_status_in_dashboard() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-test")
        iris = IrisAgent(bus=bus, tracer=tracer)
        await iris.start()

        await bus.publish(
            EventEnvelope(
                event_type="canary.started.v1",
                producer="test",
                correlation_id="c-canary",
                payload={
                    "canary_id": "CAN-002",
                    "improvement_id": "IMP-002",
                    "traffic_percent": 5.0,
                    "control_group_percent": 5.0,
                    "started_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        )

        dashboard = iris.dashboard()
        assert "CAN-002" in dashboard["canaries"]
        assert dashboard["canaries"]["CAN-002"]["status"] == "running"

    asyncio.run(_run())


def test_iris_emits_alert_on_high_cost_model_invocation() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="iris-test")
        iris = IrisAgent(
            bus=bus,
            tracer=tracer,
            alert_rules={"high_cost_usd_threshold": 100.0},
        )
        await iris.start()

        await bus.publish(
            EventEnvelope(
                event_type="model.invoked.v1",
                producer="penny",
                correlation_id="c-cost",
                payload={
                    "task_id": "T-1",
                    "task_type": "classification",
                    "model_tier": "expensive",
                    "input_tokens": 1000,
                    "output_tokens": 500,
                    "estimated_usd": 500.0,
                    "latency_ms": 1200.0,
                    "invoked_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        )

        alerts = await bus.replay(event_type="raw.alert.triggered.v1")
        cost_alerts = [a for a in alerts if a.payload["alert_type"] == "high_cost_event"]
        assert len(cost_alerts) == 1
        assert "$500.00" in cost_alerts[0].payload["message"]

    asyncio.run(_run())
