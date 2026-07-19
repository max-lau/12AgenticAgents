"""Knowledge Vault: documents, retrieval, and citation grounding for Paige."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class Document:
    """A single document in the Knowledge Vault."""

    doc_id: str
    title: str
    content: str
    source: str
    tags: list[str]

    def excerpt(self, max_chars: int = 300) -> str:
        if len(self.content) <= max_chars:
            return self.content
        return self.content[:max_chars].rsplit(" ", 1)[0] + "..."


class DocumentStore:
    """
    Lightweight TF-IDF retrieval store.

    Stage 2 replaces this with a vector DB (ChromaDB/Pinecone) and dense
    embeddings, but the RAG pattern — retrieve, cite, flag confidence —
    is identical.
    """

    def __init__(self, documents: list[Document]) -> None:
        self.documents = documents
        self._vectorizer = TfidfVectorizer(stop_words="english", lowercase=True)
        self._index: np.ndarray | None = None
        self._build_index()

    def _build_index(self) -> None:
        if not self.documents:
            self._index = np.array([])
            return
        contents = [doc.content for doc in self.documents]
        self._index = self._vectorizer.fit_transform(contents)

    def search(self, query: str, top_k: int = 3) -> list[tuple[Document, float]]:
        """Return top-k documents with cosine similarity scores."""
        if self._index is None or self._index.shape[0] == 0:
            return []
        query_vec = self._vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self._index).flatten()
        top_indices = np.argsort(scores)[::-1][:top_k]
        return [(self.documents[i], float(scores[i])) for i in top_indices if scores[i] > 0.0]


def load_default_documents() -> list[Document]:
    """Load a small but realistic Meridian Freight document set."""
    return [
        Document(
            doc_id="contract-platinum-001",
            title="Platinum Customer Service Agreement",
            content=(
                "Platinum tier customers are entitled to proactive rerouting within four hours "
                "of a Tier-1 disruption. Air-fallback costs above $50,000 per incident require "
                "CFO approval. All delay notifications must include the original ETA, revised ETA, "
                "and the reason for delay."
            ),
            source="Legal / Contracts",
            tags=["contract", "platinum", "sla"],
        ),
        Document(
            doc_id="policy-pharma-002",
            title="Pharmaceutical Cargo Handling Policy",
            content=(
                "Pharmaceutical shipments require continuous temperature monitoring. "
                "If a reroute exceeds 8 hours, an active-container or air-fallback must be used. "
                "Deviations from the cold chain must be reported to the customer within 30 minutes."
            ),
            source="Operations / Policy",
            tags=["pharma", "temperature", "cold-chain"],
        ),
        Document(
            doc_id="faq-port-closure-003",
            title="Customer FAQ: Port Closures",
            content=(
                "When a port closes unexpectedly, Meridian Freight reroutes affected shipments "
                "automatically when possible. Customers will receive updates by email and portal "
                "notification. Compensation for delays is governed by your service tier and contract."
            ),
            source="Customer Support / FAQ",
            tags=["faq", "port-closure", "notifications"],
        ),
        Document(
            doc_id="procedure-fraud-004",
            title="Reroute Request Fraud Detection Procedure",
            content=(
                "All reroute requests must be verified against the authorized contact list. "
                "Requests received outside normal business hours for the customer timezone, "
                "or requesting delivery to a warehouse registered within the last 14 days, "
                "must be escalated to the security team before execution."
            ),
            source="Security / Procedures",
            tags=["fraud", "security", "reroute"],
        ),
    ]
