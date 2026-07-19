"""Ellie — The Confidant.

Memory-Enabled Conversational Agent: short-term buffer + long-term recall,
context compression, relevance scoring, and cross-session sync.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CustomerQueryV1, CustomerResponseV1, MemoryStoredV1

from agents.ellie.memory import MemoryStore, MemoryTurn


class EllieAgent:
    """
    Ellie listens to every customer query and assistant response,
    remembers them across channels, and serves relevant context back
    to Paige or a human agent.
    """

    def __init__(
        self,
        bus: EventBus,
        memory_store: MemoryStore | None = None,
        producer_tag: str = "ellie.v1",
    ) -> None:
        self.bus = bus
        self.memory = memory_store or MemoryStore()
        self.producer_tag = producer_tag
        self._stats = {"queries_stored": 0, "responses_stored": 0}

    async def start(self) -> None:
        await self.bus.subscribe("customer.query.v1", self._on_query)
        await self.bus.subscribe("customer.response.v1", self._on_response)

    async def _on_query(self, envelope: EventEnvelope) -> None:
        query = CustomerQueryV1(**envelope.payload)
        turn = MemoryTurn(
            turn_id=str(uuid4()),
            customer_id=query.customer_id,
            channel=query.channel,
            role="customer",
            content=query.question,
            timestamp=query.asked_at,
            tags=["query"],
        )
        self.memory.add_turn(turn)
        self._stats["queries_stored"] += 1
        await self._emit_memory_stored(turn)

    async def _on_response(self, envelope: EventEnvelope) -> None:
        response = CustomerResponseV1(**envelope.payload)
        turn = MemoryTurn(
            turn_id=str(uuid4()),
            customer_id=response.customer_id,
            channel="assistant",
            role="assistant",
            content=response.answer,
            timestamp=response.generated_at,
            tags=["response", "human_fallback" if response.fallback_to_human else "answered"],
        )
        self.memory.add_turn(turn)
        self._stats["responses_stored"] += 1
        await self._emit_memory_stored(turn)

    async def _emit_memory_stored(self, turn: MemoryTurn) -> None:
        payload = MemoryStoredV1(
            customer_id=turn.customer_id,
            memory_id=turn.turn_id,
            channel=turn.channel,
            summary=turn.content[:200],
            stored_at=datetime.now(timezone.utc),
        )
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.memory.stored.v1",
                producer=self.producer_tag,
                correlation_id=f"memory-{turn.customer_id}",
                payload=payload.model_dump(),
            )
        )

    def recall(self, customer_id: str, query: str) -> str:
        """Return relevant memory context as a string for Paige."""
        recent = self.memory.get_recent_context(customer_id, max_turns=2)
        relevant = self.memory.recall(customer_id, query, top_k=2)
        all_turns = {t.turn_id: t for t in recent + relevant}
        if not all_turns:
            return ""
        parts = []
        for turn in sorted(all_turns.values(), key=lambda t: t.timestamp):
            parts.append(f"[{turn.channel}] {turn.role}: {turn.content[:160]}")
        return " | ".join(parts)

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
