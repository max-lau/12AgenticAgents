"""Paige — The Librarian.

RAG Agent with Citation Grounding: retrieves first, generates second,
cites always, flags low confidence, and falls back to a human when
grounding is insufficient.
"""

from datetime import datetime, timezone
from typing import Any, Callable

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CustomerQueryV1, CustomerResponseV1
from shared.knowledge import DocumentStore
from shared.llm import LLMClient


class PaigeAgent:
    """
    Paige answers customer questions using the Knowledge Vault.

    Every claim is tied to a source. If retrieval is weak, she does not
    invent — she flags the response and asks for a human.
    """

    def __init__(
        self,
        bus: EventBus,
        document_store: DocumentStore,
        producer_tag: str = "paige.v1",
        confidence_threshold: float = 0.2,
        memory_lookup: Callable[[str, str], str] | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.bus = bus
        self.store = document_store
        self.producer_tag = producer_tag
        self.confidence_threshold = confidence_threshold
        self.memory_lookup = memory_lookup or (lambda _cid, _q: "")
        self.llm_client = llm_client
        self._stats = {"queries_answered": 0, "human_fallbacks": 0, "documents_retrieved": 0}
        self._llm_cost_usd = 0.0
        self._llm_invocations = 0

    async def start(self) -> None:
        """Subscribe to validated customer queries."""
        await self.bus.subscribe("customer.query.v1", self._on_query)

    async def _on_query(self, envelope: EventEnvelope) -> None:
        query = CustomerQueryV1(**envelope.payload)

        # Cross-session memory from Ellie, if available.
        memory_context = self.memory_lookup(query.customer_id, query.question)
        search_query = query.question
        if memory_context:
            search_query = f"{memory_context} {query.question}"

        results = self.store.search(search_query, top_k=3)
        self._stats["documents_retrieved"] += len(results)

        response_payload = await self._compose_response(query, results)

        response_event = EventEnvelope(
            event_type="raw.customer.response.v1",
            producer=self.producer_tag,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
            payload=response_payload.model_dump(),
        )
        await self.bus.publish(response_event)

        if response_payload.fallback_to_human:
            self._stats["human_fallbacks"] += 1
        else:
            self._stats["queries_answered"] += 1

    async def _compose_response(
        self,
        query: CustomerQueryV1,
        results: list[tuple[Any, float]],
    ) -> CustomerResponseV1:
        if not results or results[0][1] < self.confidence_threshold:
            return CustomerResponseV1(
                query_id=query.query_id,
                customer_id=query.customer_id,
                answer=(
                    "I could not find a sufficiently grounded answer in our documentation. "
                    "A human agent will review your question."
                ),
                citations=[],
                confidence=0.0,
                fallback_to_human=True,
                generated_at=datetime.now(timezone.utc),
            )

        # Extractive answer: use the top matching document excerpt.
        top_doc, top_score = results[0]
        if top_score < self.confidence_threshold:
            return CustomerResponseV1(
                query_id=query.query_id,
                customer_id=query.customer_id,
                answer=(
                    "I could not find a sufficiently grounded answer in our documentation. "
                    "A human agent will review your question."
                ),
                citations=[],
                confidence=round(top_score, 3),
                fallback_to_human=True,
                generated_at=datetime.now(timezone.utc),
            )

        if self.llm_client is not None:
            answer = await self._generate_llm_answer(query, results)
        else:
            answer = (
                f"Based on {top_doc.title}: {top_doc.excerpt(max_chars=250)} "
                f"If you need the full policy, reference document {top_doc.doc_id}."
            )

        citations = [
            {
                "doc_id": doc.doc_id,
                "title": doc.title,
                "source": doc.source,
                "score": f"{score:.3f}",
            }
            for doc, score in results
        ]
        return CustomerResponseV1(
            query_id=query.query_id,
            customer_id=query.customer_id,
            answer=answer,
            citations=citations,
            confidence=round(top_score, 3),
            fallback_to_human=False,
            generated_at=datetime.now(timezone.utc),
        )

    async def _generate_llm_answer(
        self,
        query: CustomerQueryV1,
        results: list[tuple[Any, float]],
    ) -> str:
        """Use a real LLM to synthesize a grounded answer from retrieved docs."""
        context = "\n\n".join(
            f"Document {doc.doc_id} ({doc.title}): {doc.excerpt(max_chars=300)}"
            for doc, _score in results
        )
        prompt = (
            f"Customer question: {query.question}\n\n"
            f"Relevant documentation:\n{context}\n\n"
            "Answer the customer question concisely using only the information above. "
            "If the documentation does not contain the answer, say you do not know."
        )
        llm_result = await self.llm_client.generate(
            prompt=prompt,
            system="You are a concise customer-support assistant. Cite document IDs implicitly.",
            model="cheap",
        )
        self._llm_cost_usd += llm_result.estimated_usd
        self._llm_invocations += 1
        return llm_result.text

    def llm_cost(self) -> float:
        return self._llm_cost_usd

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "llm_invocations": self._llm_invocations,
            "llm_cost_usd": round(self._llm_cost_usd, 6),
        }
