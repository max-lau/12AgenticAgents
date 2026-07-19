"""End-to-end Stage 1 crisis demo: Sam, Vera, Iris."""

import asyncio
import json

from agents.iris import IrisAgent
from agents.sam import SamAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from simulators.port_authority import simulate_port_closure_burst


async def main() -> None:
    print("=" * 60)
    print("THE TWELVE - Stage 1 Sprint Demo")
    print("Sam | Vera | Iris")
    print("=" * 60)

    bus = InMemoryEventBus()

    # Boot the ensemble.
    vera = VeraAgent(bus=bus)
    sam = SamAgent(bus=bus)
    iris = IrisAgent(bus=bus)

    await vera.start()
    await sam.start()
    await iris.start()

    # Port authority sends a burst: one real closure, two duplicates, one malformed.
    print("\n[PORT AUTHORITY] Sending webhook burst...")
    burst = simulate_port_closure_burst(
        port_code="USLAX",
        include_duplicate=True,
        include_malformed=True,
    )
    for envelope in burst:
        print(f"  -> {envelope.event_type} | ref={envelope.payload.get('authority_reference', 'N/A')[:12]}")
        await bus.publish(envelope)

    # Let async handlers drain.
    await asyncio.sleep(0.1)

    # Results.
    print("\n" + "=" * 60)
    print("AGENT STATS")
    print("=" * 60)
    print(json.dumps(
        {
            "vera": vera.stats(),
            "sam": sam.stats(),
            "iris": iris.dashboard(),
        },
        indent=2,
        default=str,
    ))

    print("\n" + "=" * 60)
    print("BUS EVENT LOG")
    print("=" * 60)
    for envelope in await bus.replay():
        print(
            f"[{envelope.event_type:30}] producer={envelope.producer:15} "
            f"corr={envelope.correlation_id[:20]:20}"
        )

    print("\n" + "=" * 60)
    print("DEAD LETTERS")
    print("=" * 60)
    dead = await bus.replay(event_type="dead.letter.v1")
    if dead:
        for envelope in dead:
            print(f"  {envelope.event_type} - {envelope.correlation_id}")
    else:
        print("  No dead letters.")

    # Replay by correlation_id.
    valid_correlation = burst[0].correlation_id
    print("\n" + "=" * 60)
    print(f"REPLAY FOR {valid_correlation}")
    print("=" * 60)
    for envelope in await iris.replay(valid_correlation):
        print(f"  [{envelope.event_type}] from {envelope.producer}")

    print("\n" + "=" * 60)
    print("DEMO COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
