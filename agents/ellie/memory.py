"""Memory store for Ellie — short-term buffer + long-term recall."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class MemoryTurn:
    """One turn in a customer's conversational memory."""

    turn_id: str
    customer_id: str
    channel: str
    role: str  # "customer" or "assistant"
    content: str
    timestamp: datetime
    tags: list[str] = field(default_factory=list)


class MemoryStore:
    """
    In-memory conversation memory with cross-channel sync and relevance scoring.

    Stage 2 swaps this for a vector DB with dense embeddings and privacy
    partitioning, but the API stays the same.
    """

    def __init__(
        self,
        short_term_limit: int = 6,
        compression_threshold: int = 10,
    ) -> None:
        self.short_term_limit = short_term_limit
        self.compression_threshold = compression_threshold
        self._turns: dict[str, list[MemoryTurn]] = {}
        self._compressed_summaries: dict[str, list[dict[str, Any]]] = {}
        self._vectorizer = TfidfVectorizer(stop_words="english", lowercase=True)
        self._index: dict[str, tuple[list[MemoryTurn], Any]] = {}

    def add_turn(self, turn: MemoryTurn) -> None:
        """Store a turn and compress the buffer if it grows too long."""
        turns = self._turns.setdefault(turn.customer_id, [])
        turns.append(turn)

        # Simple compression: keep only the most recent short_term_limit turns,
        # archive the rest as a compressed summary.
        if len(turns) > self.compression_threshold:
            archived = turns[: -self.short_term_limit]
            summary = self._summarize(archived)
            summaries = self._compressed_summaries.setdefault(turn.customer_id, [])
            summaries.append(
                {
                    "summary": summary,
                    "from_turn_id": archived[0].turn_id,
                    "to_turn_id": archived[-1].turn_id,
                    "compressed_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            self._turns[turn.customer_id] = turns[-self.short_term_limit :]

        self._rebuild_index(turn.customer_id)

    def recall(self, customer_id: str, query: str, top_k: int = 2) -> list[MemoryTurn]:
        """Return the most relevant past turns for a customer and query."""
        turns = self._turns.get(customer_id, [])
        if not turns:
            return []
        contents = [t.content for t in turns]
        try:
            index = self._vectorizer.fit_transform(contents)
            query_vec = self._vectorizer.transform([query])
            scores = cosine_similarity(query_vec, index).flatten()
            top_indices = np.argsort(scores)[::-1][:top_k]
            return [turns[i] for i in top_indices if scores[i] > 0.0]
        except ValueError:
            # Not enough vocabulary — fall back to most recent turns.
            return turns[-top_k:]

    def get_recent_context(self, customer_id: str, max_turns: int = 4) -> list[MemoryTurn]:
        """Return the recent short-term buffer for a customer."""
        turns = self._turns.get(customer_id, [])
        return turns[-max_turns:]

    def summary(self, customer_id: str) -> str:
        """Produce a one-line summary of what Ellie remembers about the customer."""
        turns = self._turns.get(customer_id, [])
        summaries = self._compressed_summaries.get(customer_id, [])
        parts = []
        if summaries:
            parts.append(f"{len(summaries)} compressed conversation summary(s)")
        if turns:
            channels = sorted({t.channel for t in turns})
            parts.append(f"last {len(turns)} turn(s) across channels: {', '.join(channels)}")
        return "; ".join(parts) if parts else "No memory yet."

    @staticmethod
    def _summarize(turns: list[MemoryTurn]) -> str:
        """Very simple extractive summary: concatenate customer commitments."""
        customer_messages = [t.content for t in turns if t.role == "customer"]
        return " | ".join(customer_messages[-3:])

    def _rebuild_index(self, customer_id: str) -> None:
        """Placeholder for dense embedding index rebuild in Stage 2."""
        pass
