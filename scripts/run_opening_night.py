"""Opening-night performance: the full Twelve ensemble on stage.

This script runs the complete crisis narrative with all 12 agents,
scene by scene, like a playbill. It is designed to be read, studied,
and presented.
"""

import asyncio
import json
import os
from datetime import datetime, timezone

from agents.duke import DukeAgent
from agents.echo import EchoAgent
from agents.ellie import EllieAgent
from agents.frank import FrankAgent
from agents.grace import GraceAgent
from agents.iris import IrisAgent
from agents.paige import PaigeAgent
from agents.penny import PennyAgent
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
    CustomerQueryV1,
)
from shared.knowledge import DocumentStore, load_default_documents
from shared.llm import DeepSeekClient, DeepSeekLLMClient
from shared.observability.tracer import Tracer
from simulators.port_authority import simulate_port_closure_burst


async def main() -> None:
    deepseek_api_key = os.environ.get("DEEPSEEK_API_KEY")
    real_llm_mode = bool(deepseek_api_key)

    print("=" * 78)
    print("THE TWELVE - Opening Night")
    print("A Stage-1 Solo Performance: Twelve Agents, One Crisis, One Learning Loop")
    if real_llm_mode:
        print("[STAGE 2 PREVIEW] Real DeepSeek LLM calls enabled for Paige, Ray, Simon, Penny")
    else:
        print("[SIMULATION MODE] Set DEEPSEEK_API_KEY to enable real LLM calls")
    print("=" * 78)

    bus = InMemoryEventBus()
    tracer = Tracer(service_name="iris-opening-night")

    # Optional Stage 2 LLM client shared by the narrative agents.
    llm_client: DeepSeekLLMClient | None = None
    if real_llm_mode:
        llm_client = DeepSeekLLMClient(DeepSeekClient(api_key=deepseek_api_key))

    # Cast of twelve.
    vera = VeraAgent(bus=bus)
    sam = SamAgent(bus=bus)
    iris = IrisAgent(
        bus=bus,
        tracer=tracer,
        alert_rules={"high_cost_usd_threshold": 2_500.0},
    )
    paige = PaigeAgent(
        bus=bus,
        document_store=DocumentStore(load_default_documents()),
        llm_client=llm_client,
    )
    ellie = EllieAgent(bus=bus)
    penny = PennyAgent(
        bus=bus,
        deepseek_client=llm_client._client if llm_client else None,
        use_real_llm=real_llm_mode,
    )
    ray = RayAgent(bus=bus, llm_client=llm_client)
    duke = DukeAgent(bus=bus)
    simon = SimonAgent(bus=bus, llm_client=llm_client)
    grace = GraceAgent(
        bus=bus,
        auto_resolve={
            "fraud_confirmation": "approved",
            "emergency_reroute": "approved",
        },
    )
    echo = EchoAgent(bus=bus)
    frank = FrankAgent(bus=bus)

    cast = [vera, sam, iris, paige, ellie, penny, ray, duke, simon, grace, echo, frank]
    for agent in cast:
        await agent.start()

    # PROLOGUE
    print("\n[PROLOGUE] The Port Authority sends a closure burst — duplicates and one malformed.")
    burst = simulate_port_closure_burst()
    for envelope in burst:
        await bus.publish(envelope)
    await asyncio.sleep(0.05)

    # All opening-night scenes share one business thread.
    correlation_id = burst[0].correlation_id

    crises = await bus.replay(event_type="crisis.declared.v1")
    print(f"  Despite {len(await bus.replay(event_type='port.closure.v1'))} validated closures, "
          f"Sam declares exactly {len(crises)} crisis.")

    # ACT I — Customer impact and memory.
    print("\n[ACT I — SCENE 1] Paige, The Librarian, answers a customer.")
    query = CustomerQueryV1(
        query_id="Q-OPENING-001",
        customer_id="CUST-42",
        channel="chat",
        question="Will my shipment be delayed by the port closure?",
        asked_at=datetime.now(timezone.utc),
    )
    await bus.publish(
        EventEnvelope(
            event_type="raw.customer.query.v1",
            producer="customer_portal",
            correlation_id=correlation_id,
            payload=query.model_dump(),
        )
    )
    await asyncio.sleep(0.05)

    responses = await bus.replay(event_type="customer.response.v1")
    if responses:
        p = responses[0].payload
        print(f"  Paige answers with confidence {p['confidence']} and {len(p['citations'])} citations.")
        if p["fallback_to_human"]:
            print("  → Falls back to human because grounding is weak.")

    memories = await bus.replay(event_type="memory.stored.v1")
    print(f"\n[ACT I — SCENE 2] Ellie, The Confidant, stores cross-channel memory: {len(memories)} memory(s).")

    # ACT II — Investigation, orchestration, debate, approvals.
    print("\n[ACT II — SCENE 3] Ray, The Detective, investigates the reroute request...")
    frauds = await bus.replay(event_type="fraud.suspected.v1")
    if frauds:
        p = frauds[0].payload
        print(f"  Case {p['case_id']} | confidence {p['confidence']}")

    print("\n[ACT II — SCENE 4] Grace, The Diplomat, secures human approval...")
    approvals = await bus.replay(event_type="approval.resolved.v1")
    print(f"  High-stakes approvals resolved: {len(approvals)}")

    print("\n[ACT II — SCENE 5] Duke, The Conductor, coordinates rerouting tools in parallel...")
    tools = await bus.replay(event_type="tool.invoked.v1")
    plans = await bus.replay(event_type="reroute.plan.v1")
    print(f"  Tools invoked: {len(tools)}")
    if plans:
        p = plans[0].payload
        print(f"  Plan {p['plan_id']} ready: ${p['estimated_cost_usd']:,.2f}, {p['estimated_time_hours']} hours")

    print("\n[ACT II — SCENE 6] Simon, The War Room, debates strategy...")
    strategies = await bus.replay(event_type="strategy.recommended.v1")
    if strategies:
        p = strategies[0].payload
        print(f"  Recommendation: {p['recommendation']}")
        print(f"  Minority report: {p['minority_report'][:100]}...")

    # ACT III — Resolution, evaluation, playbook improvement.
    print("\n[ACT III — SCENE 7] The orchestrator resolves the crisis...")
    incident_id = crises[0].payload["incident_id"] if crises else "INC-OPENING-001"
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
            correlation_id=correlation_id,
            payload=resolved.model_dump(),
        )
    )
    await asyncio.sleep(0.05)

    print("\n[ACT III — SCENE 8] Echo, The Mirror, evaluates the response...")
    evaluations = await bus.replay(event_type="evaluation.complete.v1")
    if evaluations:
        p = evaluations[0].payload
        print(f"  Overall score: {p['overall_score']}")
        for dimension, score in p["scores"].items():
            print(f"    - {dimension}: {score}")

    improvements = await bus.replay(event_type="playbook.improved.v1")
    print(f"\n[ACT III — SCENE 9] Echo prescribes {len(improvements)} playbook improvement(s).")
    for envelope in improvements:
        p = envelope.payload
        print(f"    - {p['target_agent']}: {p['expected_impact']}")

    # ACT IV — Canary monitoring and rollback.
    print("\n[ACT IV — SCENE 10] Iris monitors a canary rollout that regresses...")
    improvement_id = improvements[0].payload["improvement_id"] if improvements else "IMP-DEMO"
    canary_id = "CAN-OPENING-001"
    await bus.publish(
        EventEnvelope(
            event_type="raw.canary.started.v1",
            producer="iris",
            correlation_id=correlation_id,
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
            correlation_id=correlation_id,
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
    if rollback_alerts:
        print(f"  CRITICAL: {rollback_alerts[0].payload['message']}")

    # Penny spotlight (pull-style demonstration).
    print("\n[SPOTLIGHT] Penny, The Producer, routes a task cost-aware...")
    result = await penny.invoke(
        task_id="T-OPENING-001",
        task_type="summarize",
        prompt="Summarize the port closure impact in one sentence.",
    )
    print(f"  Task routed to {result.model_tier} model at ${result.estimated_usd:.4f}")

    # EPILOGUE — Frank catalogs patterns.
    print("\n[EPILOGUE] Frank, The Archivist, catalogs reusable patterns...")
    patterns = await bus.replay(event_type="pattern.cataloged.v1")
    print(f"  Patterns cataloged: {len(patterns)}")
    for envelope in patterns:
        p = envelope.payload
        print(f"    - {p['pattern_name']} (agents: {', '.join(p['participating_agents'])})")

    # Curtain call.
    print("\n" + "=" * 78)
    print("CURTAIN CALL — Agent Contributions")
    print("=" * 78)

    llm_summary = {
        "mode": "real (DeepSeek)" if real_llm_mode else "simulated",
        "total_invocations": llm_client.total_invocations if llm_client else 0,
        "total_input_tokens": llm_client.total_input_tokens if llm_client else 0,
        "total_output_tokens": llm_client.total_output_tokens if llm_client else 0,
        "total_cost_usd": round(llm_client.total_cost_usd, 6) if llm_client else 0.0,
    }
    print("\nREAL-TIME LLM SUMMARY")
    print(json.dumps(llm_summary, indent=2))

    print("\nAGENT STATS")
    print(json.dumps(
        {
            "vera": vera.stats(),
            "sam": sam.stats(),
            "iris": iris.dashboard(),
            "paige": paige.stats(),
            "ellie": ellie.stats(),
            "penny": penny.stats(),
            "ray": ray.stats(),
            "duke": duke.stats(),
            "simon": simon.stats(),
            "grace": grace.stats(),
            "echo": echo.stats(),
            "frank": frank.stats(),
        },
        indent=2,
        default=str,
    ))

    print("\n" + "=" * 78)
    print("OPENING NIGHT COMPLETE — Standing ovation for the ensemble.")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
