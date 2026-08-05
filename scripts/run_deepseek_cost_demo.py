"""Stage 2 demo: Penny routes real DeepSeek calls with cost-aware logic.

Requires DEEPSEEK_API_KEY to be set in the environment.
"""

import asyncio
import os

from agents.penny import PennyAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.llm import DeepSeekClient


async def main() -> None:
    print("=" * 70)
    print("THE TWELVE - Stage 2 Preview: DeepSeek Cost-Aware Routing")
    print("=" * 70)

    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("\nDEEPSEEK_API_KEY is not set.")
        print("Set it with: export DEEPSEEK_API_KEY='sk-...'")
        print("Then run this demo again.")
        return

    print("\nDeepSeek API key found. Making real model calls...")

    bus = InMemoryEventBus()
    vera = VeraAgent(bus=bus)
    await vera.start()

    deepseek = DeepSeekClient(api_key=api_key)
    penny = PennyAgent(bus=bus, deepseek_client=deepseek, use_real_llm=True)

    # Cheap task: simple status check → deepseek-v4-flash
    print("\n[CHEAP TASK] 'What is my shipment status?'")
    cheap_result = await penny.invoke(
        task_id="ds-cheap-001",
        task_type="status_check",
        prompt="What is my shipment status?",
    )
    print(f"  Model: {cheap_result.model_name}")
    print(f"  Tokens: {cheap_result.input_tokens} in / {cheap_result.output_tokens} out")
    print(f"  Cost: ${cheap_result.estimated_usd:.6f}")
    print(f"  Latency: {cheap_result.latency_ms:.1f} ms")
    print(f"  Response preview: {cheap_result.text[:120]}...")

    # Expensive task: fraud investigation → deepseek-v4-pro
    print("\n[EXPENSIVE TASK] 'Investigate this suspicious reroute request...'")
    expensive_result = await penny.invoke(
        task_id="ds-expensive-001",
        task_type="detective",
        prompt=(
            "Investigate this suspicious reroute request. The shipment was "
            "originally bound for Los Angeles but was redirected to a warehouse "
            "in a different state without customer approval. List red flags and "
            "recommend next steps."
        ),
    )
    print(f"  Model: {expensive_result.model_name}")
    print(f"  Tokens: {expensive_result.input_tokens} in / {expensive_result.output_tokens} out")
    print(f"  Cost: ${expensive_result.estimated_usd:.6f}")
    print(f"  Latency: {expensive_result.latency_ms:.1f} ms")
    print(f"  Response preview: {expensive_result.text[:200]}...")

    savings = expensive_result.estimated_usd - cheap_result.estimated_usd
    print("\n" + "=" * 70)
    print("COST COMPARISON")
    print("=" * 70)
    print(f"  Cheap task cost:    ${cheap_result.estimated_usd:.6f}")
    print(f"  Expensive task cost: ${expensive_result.estimated_usd:.6f}")
    print(f"  Savings from routing cheap task to Flash: ${savings:.6f}")
    print(f"  Penny stats: {penny.stats()}")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
