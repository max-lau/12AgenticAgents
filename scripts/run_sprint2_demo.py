"""End-to-end Sprint 2 demo: Paige, Ellie, Penny + existing ensemble."""

import asyncio
import json
from datetime import datetime, timezone

from agents.ellie import EllieAgent
from agents.iris import IrisAgent
from agents.paige import PaigeAgent
from agents.penny import PennyAgent
from agents.sam import SamAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CustomerQueryV1
from shared.knowledge import DocumentStore, load_default_documents
from simulators.port_authority import simulate_port_closure_burst


async def main() -> None:
    print("=" * 70)
    print("THE TWELVE - Sprint 2 Demo")
    print("Paige | Ellie | Penny (with Sam, Vera, Iris)")
    print("=" * 70)

    bus = InMemoryEventBus()
    tracer = __import__("shared.observability.tracer", fromlist=["Tracer"]).Tracer()

    # Boot all agents.
    vera = VeraAgent(bus=bus)
    sam = SamAgent(bus=bus)
    ellie = EllieAgent(bus=bus)
    paige = PaigeAgent(
        bus=bus,
        document_store=DocumentStore(load_default_documents()),
        memory_lookup=lambda cid, q: ellie.recall(cid, q),
    )
    penny = PennyAgent(bus=bus)
    iris = IrisAgent(bus=bus, tracer=tracer)

    for agent in [vera, sam, ellie, paige, penny, iris]:
        await agent.start()

    # --- Act I reprise: port closure ---
    print("\n[ACT I REPRISE] Port authority sends closure burst...")
    for envelope in simulate_port_closure_burst():
        await bus.publish(envelope)
    await asyncio.sleep(0.05)

    crises = await bus.replay(event_type="crisis.declared.v1")
    print(f"  Crisis declared: {len(crises)} time(s)")

    # --- Scene 3: Paige answers with citations, Ellie remembers ---
    print("\n[SCENE 3] Customer asks via chat, then returns via email...")

    queries = [
        CustomerQueryV1(
            query_id="q-chat-1",
            customer_id="CUST-42",
            channel="chat",
            question="My pharma shipment is temperature sensitive. What are my reroute options?",
            asked_at=datetime.now(timezone.utc),
        ),
        CustomerQueryV1(
            query_id="q-email-1",
            customer_id="CUST-42",
            channel="email",
            question="What does my platinum contract say about rerouting during a port closure?",
            asked_at=datetime.now(timezone.utc),
        ),
        CustomerQueryV1(
            query_id="q-portal-1",
            customer_id="CUST-7",
            channel="portal",
            question="What is the CEO's favorite color?",
            asked_at=datetime.now(timezone.utc),
        ),
    ]

    for query in queries:
        await bus.publish(
            EventEnvelope(
                event_type="raw.customer.query.v1",
                producer="ui.simulator",
                correlation_id=f"thread-{query.customer_id}",
                payload=query.model_dump(),
            )
        )
        # Let Paige/Ellie process.
        await asyncio.sleep(0.02)

    responses = await bus.replay(event_type="customer.response.v1")
    for envelope in responses:
        payload = envelope.payload
        print(f"\n  Customer {payload['customer_id']} | confidence={payload['confidence']:.2f} | human_fallback={payload['fallback_to_human']}")
        print(f"  Q: {next(q.question for q in queries if q.query_id == payload['query_id'])}")
        print(f"  A: {payload['answer'][:180]}...")
        for citation in payload["citations"]:
            print(f"     -> {citation['title']} ({citation['source']}) score={citation['score']}")

    # --- Penny routes model calls ---
    print("\n[PRODUCER] Penny routes three tasks with cost analytics...")
    tasks = [
        ("t-status", "status_check", "Is shipment SHP-1001 delayed?"),
        ("t-faq", "faq", "What happens when a port closes?"),
        ("t-fraud", "detective", "Investigate the forged reroute request to the new warehouse."),
    ]
    for task_id, task_type, prompt in tasks:
        result = await penny.invoke(task_id=task_id, task_type=task_type, prompt=prompt)
        print(f"  {task_type:15} -> {result.model_tier:9} ${result.estimated_usd:.5f} conf={result.confidence:.2f}")

    # --- Dashboard ---
    print("\n" + "=" * 70)
    print("SPRINT 2 DASHBOARD")
    print("=" * 70)
    print(json.dumps(
        {
            "vera": vera.stats(),
            "sam": sam.stats(),
            "ellie": ellie.stats(),
            "paige": paige.stats(),
            "penny": penny.stats(),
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
