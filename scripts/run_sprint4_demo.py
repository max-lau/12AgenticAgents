"""End-to-end Sprint 4 demo: Echo self-reflection + mature Iris."""

import asyncio
import json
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
    CrisisResolvedV1,
)
from shared.observability.tracer import Tracer
from simulators.port_authority import simulate_port_closure_burst


async def main() -> None:
    print("=" * 70)
    print("THE TWELVE - Sprint 4 Demo")
    print("Echo | Mature Iris (alerts, canary, rollback)")
    print("Ensemble: Sam, Vera, Ray, Duke, Simon, Grace, Iris")
    print("=" * 70)

    bus = InMemoryEventBus()
    tracer = Tracer(service_name="iris-sprint4")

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
    echo = EchoAgent(bus=bus)
    iris = IrisAgent(
        bus=bus,
        tracer=tracer,
        alert_rules={"high_cost_usd_threshold": 2_500.0},
    )

    for agent in [vera, sam, ray, duke, simon, grace, echo, iris]:
        await agent.start()

    # Act I: port closure and crisis declaration.
    print("\n[ACT I] Port authority sends closure burst...")
    for envelope in simulate_port_closure_burst():
        await bus.publish(envelope)
    await asyncio.sleep(0.05)

    crises = await bus.replay(event_type="crisis.declared.v1")
    print(f"  Crisis declared: {len(crises)} time(s)")

    # Act II: Sprint 3 agents run their playbooks.
    print("\n[ACT II] Ray, Duke, Simon, and Grace execute their playbooks...")
    frauds = await bus.replay(event_type="fraud.suspected.v1")
    plans = await bus.replay(event_type="reroute.plan.v1")
    strategies = await bus.replay(event_type="strategy.recommended.v1")
    approvals = await bus.replay(event_type="approval.resolved.v1")
    print(f"  Fraud suspected: {len(frauds)}")
    print(f"  Reroute plans: {len(plans)}")
    print(f"  Strategies recommended: {len(strategies)}")
    print(f"  Approvals resolved: {len(approvals)}")

    # Act III: Echo evaluates the resolved crisis.
    print("\n[ACT III - SCENE 10] Echo, The Mirror, reflects on the response...")
    incident_id = "INC-SPRINT4-001"
    if crises:
        incident_id = crises[0].payload["incident_id"]

    resolved = CrisisResolvedV1(
        incident_id=incident_id,
        resolution_summary="Rerouted shipments, confirmed fraud, reopened port.",
        shipments_saved=1720,
        hours_automated=18,
        fraud_loss_prevented_usd=1_200_000.0,
        ai_cost_usd=2_800.0,
        resolved_at=datetime.now(timezone.utc),
    )
    await bus.publish(
        EventEnvelope(
            event_type="raw.crisis.resolved.v1",
            producer="orchestrator",
            correlation_id="thread-sprint4",
            payload=resolved.model_dump(),
        )
    )
    await asyncio.sleep(0.05)

    evaluations = await bus.replay(event_type="evaluation.complete.v1")
    if evaluations:
        p = evaluations[0].payload
        print(f"  Evaluation {p['evaluation_id']} overall score: {p['overall_score']}")
        print("  Scores:")
        for dimension, score in p["scores"].items():
            print(f"    - {dimension}: {score}")

    improvements = await bus.replay(event_type="playbook.improved.v1")
    print(f"  Playbook improvements proposed: {len(improvements)}")
    for envelope in improvements:
        p = envelope.payload
        print(f"    - {p['target_agent']}: {p['expected_impact']}")

    # Act IV: Iris runs a canary, and it rolls back.
    print("\n[ACT IV - SCENE 11] Iris monitors a canary rollout that regresses...")
    canary_id = "CAN-SPRINT4-001"
    improvement_id = improvements[0].payload["improvement_id"] if improvements else "IMP-DEMO"

    await bus.publish(
        EventEnvelope(
            event_type="raw.canary.started.v1",
            producer="iris",
            correlation_id="thread-sprint4",
            payload=CanaryStartedV1(
                canary_id=canary_id,
                improvement_id=improvement_id,
                traffic_percent=10.0,
                control_group_percent=10.0,
                started_at=datetime.now(timezone.utc),
            ).model_dump(),
        )
    )

    await bus.publish(
        EventEnvelope(
            event_type="raw.canary.completed.v1",
            producer="iris",
            correlation_id="thread-sprint4",
            payload=CanaryCompletedV1(
                canary_id=canary_id,
                improvement_id=improvement_id,
                result="rolled_back",
                treatment_metrics={"error_rate": 0.095, "latency_ms": 450.0},
                control_metrics={"error_rate": 0.020, "latency_ms": 300.0},
                reason="Treatment error rate exceeded safety threshold",
                completed_at=datetime.now(timezone.utc),
            ).model_dump(),
        )
    )
    await asyncio.sleep(0.05)

    alerts = await bus.replay(event_type="alert.triggered.v1")
    rollback_alerts = [a for a in alerts if a.payload["alert_type"] == "canary_rollback"]
    print(f"  Canary alerts triggered: {len(alerts)}")
    if rollback_alerts:
        print(f"    - CRITICAL: {rollback_alerts[0].payload['message']}")

    # Dashboard.
    print("\n" + "=" * 70)
    print("SPRINT 4 DASHBOARD")
    print("=" * 70)
    print(json.dumps(
        {
            "vera": vera.stats(),
            "sam": sam.stats(),
            "ray": ray.stats(),
            "duke": duke.stats(),
            "simon": simon.stats(),
            "grace": grace.stats(),
            "echo": echo.stats(),
            "iris": iris.dashboard(),
        },
        indent=2,
        default=str,
    ))

    print("\n" + "=" * 70)
    print("DEMO COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
