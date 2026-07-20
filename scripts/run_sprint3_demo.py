"""End-to-end Sprint 3 demo: Ray, Duke, Simon, Grace + ensemble."""

import asyncio
import json

from agents.duke import DukeAgent
from agents.grace import GraceAgent
from agents.iris import IrisAgent
from agents.ray import RayAgent
from agents.sam import SamAgent
from agents.simon import SimonAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.observability.tracer import Tracer
from simulators.port_authority import simulate_port_closure_burst


async def main() -> None:
    print("=" * 70)
    print("THE TWELVE - Sprint 3 Demo")
    print("Ray | Duke | Simon | Grace (with Sam, Vera, Iris)")
    print("=" * 70)

    bus = InMemoryEventBus()
    tracer = Tracer(service_name="iris-sprint3")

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
    iris = IrisAgent(bus=bus, tracer=tracer)

    for agent in [vera, sam, ray, duke, simon, grace, iris]:
        await agent.start()

    # Act I: port closure.
    print("\n[ACT I] Port authority sends closure burst...")
    for envelope in simulate_port_closure_burst():
        await bus.publish(envelope)
    await asyncio.sleep(0.05)

    crises = await bus.replay(event_type="crisis.declared.v1")
    print(f"  Crisis declared: {len(crises)} time(s)")

    # Act II: Ray investigates fraud.
    print("\n[ACT II - SCENE 5] Ray, The Detective, investigates the reroute request...")
    frauds = await bus.replay(event_type="fraud.suspected.v1")
    if frauds:
        payload = frauds[0].payload
        print(f"  Case {payload['case_id']} | shipment {payload['shipment_id']}")
        print(f"  Confidence: {payload['confidence']}")
        print("  Reasoning trace:")
        for step in payload["reasoning"][:9]:
            for key, value in step.items():
                print(f"    - {key}: {str(value)[:100]}")

    # Grace pauses for approval.
    print("\n[ACT II - SCENE 9] Grace, The Diplomat, pauses for human approval...")
    approvals = await bus.replay(event_type="approval.resolved.v1")
    for envelope in approvals:
        p = envelope.payload
        print(f"  Request {p['request_id']}: {p['decision']} by {p['decider']}")
    pending = grace.pending_requests()
    if pending:
        print(f"  Pending human decisions: {len(pending)}")
        for request_id in pending:
            print(f"    - {request_id} awaiting human input")

    # Duke coordinates rerouting.
    print("\n[ACT II - SCENE 6] Duke, The Conductor, coordinates rerouting tools...")
    plans = await bus.replay(event_type="reroute.plan.v1")
    if plans:
        p = plans[0].payload
        print(f"  Plan {p['plan_id']}")
        print(f"  Estimated cost: ${p['estimated_cost_usd']:,.2f}")
        print(f"  Estimated time: {p['estimated_time_hours']} hours")
        print("  Shipments (air-slot conflict resolved):")
        for shipment in p["shipments"]:
            print(f"    - {shipment['shipment_id']} ({shipment['cargo_class']}) air_slot={shipment['air_slot_assigned']}")

    tools = await bus.replay(event_type="tool.invoked.v1")
    print(f"  Tools invoked in parallel: {len(tools)}")

    # Simon runs the war room.
    print("\n[ACT II - SCENE 7] Simon, The War Room, debates rerouting strategy...")
    strategies = await bus.replay(event_type="strategy.recommended.v1")
    if strategies:
        p = strategies[0].payload
        print(f"  Recommendation: {p['recommendation']}")
        print(f"  Confidence: {p['confidence']}")
        print(f"  Minority report: {p['minority_report'][:120]}...")

    # Dashboard.
    print("\n" + "=" * 70)
    print("SPRINT 3 DASHBOARD")
    print("=" * 70)
    print(json.dumps(
        {
            "vera": vera.stats(),
            "sam": sam.stats(),
            "ray": ray.stats(),
            "duke": duke.stats(),
            "simon": simon.stats(),
            "grace": grace.stats(),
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
