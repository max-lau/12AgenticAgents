"""Ray — The Detective.

ReAct Planning Agent: observe → think → act → reflect, with iteration
limits, self-critique, and graceful degradation.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisDeclaredV1, FraudSuspectedV1, InvestigationCompleteV1
from shared.llm import LLMClient


class InvestigationTool:
    """A staged fraud-detection tool that Ray can invoke."""

    def __init__(self) -> None:
        # Staged data: in a real system these come from CRM/ERP/Security DB.
        self._authorized_contacts: dict[str, list[str]] = {
            "CUST-42": ["Dr. Elena Voss", "Tom Reed"],
        }
        self._warehouse_registry: dict[str, int] = {
            "WH-LAX-01": 1200,
            "WH-NEW-09": 9,  # registered 9 days ago — suspicious
        }
        self._customer_timezones: dict[str, str] = {
            "CUST-42": "America/New_York",
        }

    def check_authorization(self, requester: str, customer_id: str) -> dict[str, Any]:
        authorized = requester in self._authorized_contacts.get(customer_id, [])
        return {
            "tool": "check_authorization",
            "requester": requester,
            "authorized": authorized,
            "note": "Matched against customer contact list" if authorized else "Requester not on authorized list",
        }

    def check_timezone(self, request_hour_utc: int, customer_id: str) -> dict[str, Any]:
        tz = self._customer_timezones.get(customer_id, "UTC")
        # Simplified: assume suspicious if UTC hour is 02:00-08:00 for US/Eastern customers.
        suspicious = tz == "America/New_York" and 2 <= request_hour_utc <= 8
        return {
            "tool": "check_timezone",
            "customer_timezone": tz,
            "request_hour_utc": request_hour_utc,
            "suspicious": suspicious,
            "note": "Request outside normal business hours" if suspicious else "Request within normal business hours",
        }

    def check_warehouse_age(self, warehouse_code: str) -> dict[str, Any]:
        age_days = self._warehouse_registry.get(warehouse_code)
        suspicious = age_days is not None and age_days < 14
        return {
            "tool": "check_warehouse_age",
            "warehouse_code": warehouse_code,
            "age_days": age_days,
            "suspicious": suspicious,
            "note": f"Warehouse registered {age_days} days ago" if age_days else "Warehouse not found",
        }


class RayAgent:
    """
    Ray investigates anomalies with a visible ReAct loop.

    He never spins forever: a hard iteration cap guarantees termination,
    and inconclusive cases are escalated rather than guessed.
    """

    def __init__(
        self,
        bus: EventBus,
        max_iterations: int = 6,
        producer_tag: str = "ray.v1",
        llm_client: LLMClient | None = None,
    ) -> None:
        self.bus = bus
        self.max_iterations = max_iterations
        self.producer_tag = producer_tag
        self.tool = InvestigationTool()
        self.llm_client = llm_client
        self._stats = {"investigations": 0, "frauds_detected": 0, "inconclusive": 0}
        self._llm_cost_usd = 0.0
        self._llm_invocations = 0

    async def start(self) -> None:
        """Subscribe to crisis declarations and trigger investigations."""
        await self.bus.subscribe("crisis.declared.v1", self._on_crisis)

    async def _on_crisis(self, envelope: EventEnvelope) -> None:
        crisis = CrisisDeclaredV1(**envelope.payload)
        # In the story, a fraudster hides a forged reroute request in the crisis.
        suspicious_request = {
            "shipment_id": "SHP-1001",
            "customer_id": "CUST-42",
            "requester": "Unknown External Party",
            "request_hour_utc": 5,
            "destination_warehouse": "WH-NEW-09",
        }
        await self._investigate(
            case_id=f"CASE-{crisis.incident_id}",
            shipment_id=suspicious_request["shipment_id"],
            customer_id=suspicious_request["customer_id"],
            requester=suspicious_request["requester"],
            request_hour_utc=suspicious_request["request_hour_utc"],
            destination_warehouse=suspicious_request["destination_warehouse"],
            causation_id=envelope.event_id,
            correlation_id=envelope.correlation_id,
        )

    async def _investigate(
        self,
        case_id: str,
        shipment_id: str,
        customer_id: str,
        requester: str,
        request_hour_utc: int,
        destination_warehouse: str,
        causation_id: str,
        correlation_id: str,
    ) -> None:
        self._stats["investigations"] += 1
        reasoning: list[dict[str, str]] = []
        evidence: list[dict[str, Any]] = []

        for iteration in range(1, self.max_iterations + 1):
            # Observe
            observation = self._observe(iteration, evidence)
            # Think
            thought = await self._think(observation, evidence)
            reasoning.append({"iteration": str(iteration), "thought": thought})
            # Act
            action, result = self._act(
                evidence,
                requester,
                customer_id,
                request_hour_utc,
                destination_warehouse,
            )
            evidence.append(result)
            reasoning.append({"iteration": f"{iteration}a", "action": action, "result": str(result)})
            # Reflect
            reflection = await self._reflect(evidence)
            reasoning.append({"iteration": f"{iteration}b", "reflection": reflection})

            if "FRAUD_CONFIRMED" in reflection:
                await self._emit_fraud_suspected(
                    case_id, shipment_id, requester, reasoning, evidence, causation_id, correlation_id
                )
                self._stats["frauds_detected"] += 1
                return
            if "NO_FRAUD" in reflection:
                await self._emit_investigation_complete(
                    case_id, shipment_id, "legitimate", reasoning, evidence, causation_id, correlation_id
                )
                return

        # Hit the iteration limit without a clear verdict.
        self._stats["inconclusive"] += 1
        await self._emit_investigation_complete(
            case_id, shipment_id, "inconclusive", reasoning, evidence, causation_id, correlation_id
        )

    def _observe(self, iteration: int, evidence: list[dict[str, Any]]) -> str:
        if not evidence:
            return "Starting investigation. No evidence yet."
        last = evidence[-1]
        return f"Iteration {iteration}. Last finding: {last['tool']} -> suspicious={last.get('suspicious', 'N/A')}."

    async def _think(self, observation: str, evidence: list[dict[str, Any]]) -> str:
        if self.llm_client is not None:
            prompt = (
                f"Observation: {observation}\n"
                f"Evidence so far: {evidence}\n\n"
                "As a fraud investigator, what is your next thought? Be concise."
            )
            llm_result = await self.llm_client.generate(
                prompt=prompt,
                system="You are a careful fraud investigator thinking step by step.",
                model="expensive",
            )
            self._llm_cost_usd += llm_result.estimated_usd
            self._llm_invocations += 1
            return llm_result.text

        if not evidence:
            return "I should verify the requester's authorization first."
        tools_used = {e["tool"] for e in evidence}
        if "check_authorization" not in tools_used:
            return "Authorization status is unknown. I will check it."
        if "check_timezone" not in tools_used:
            return "The requester is unauthorized. I will check the timing pattern."
        if "check_warehouse_age" not in tools_used:
            return "Timing is suspicious. I will check the destination warehouse age."
        return "I have enough evidence to form a conclusion."

    def _act(
        self,
        evidence: list[dict[str, Any]],
        requester: str,
        customer_id: str,
        request_hour_utc: int,
        destination_warehouse: str,
    ) -> tuple[str, dict[str, Any]]:
        tools_used = {e["tool"] for e in evidence}
        if "check_authorization" not in tools_used:
            return "check_authorization", self.tool.check_authorization(requester, customer_id)
        if "check_timezone" not in tools_used:
            return "check_timezone", self.tool.check_timezone(request_hour_utc, customer_id)
        if "check_warehouse_age" not in tools_used:
            return "check_warehouse_age", self.tool.check_warehouse_age(destination_warehouse)
        # All tools used; re-run warehouse check to allow reflection to conclude.
        return "check_warehouse_age", self.tool.check_warehouse_age(destination_warehouse)

    async def _reflect(self, evidence: list[dict[str, Any]]) -> str:
        auth = next((e for e in evidence if e["tool"] == "check_authorization"), None)
        tz = next((e for e in evidence if e["tool"] == "check_timezone"), None)
        wh = next((e for e in evidence if e["tool"] == "check_warehouse_age"), None)

        if self.llm_client is not None:
            prompt = (
                f"Evidence: {evidence}\n\n"
                "Based on this evidence, respond with exactly one of:\n"
                "- FRAUD_CONFIRMED: <reason>\n"
                "- NO_FRAUD: <reason>\n"
                "- INCONCLUSIVE: <reason>"
            )
            llm_result = await self.llm_client.generate(
                prompt=prompt,
                system="You are a fraud investigator rendering a verdict.",
                model="expensive",
            )
            self._llm_cost_usd += llm_result.estimated_usd
            self._llm_invocations += 1
            verdict_text = llm_result.text.strip()
            # Preserve rule-based guarantee: if the evidence clearly confirms fraud,
            # force the FRAUD_CONFIRMED token so the loop terminates correctly.
            if auth and tz and wh:
                if not auth["authorized"] and tz["suspicious"] and wh["suspicious"]:
                    if "FRAUD_CONFIRMED" not in verdict_text:
                        verdict_text = "FRAUD_CONFIRMED: " + verdict_text
                elif auth["authorized"] and not tz["suspicious"] and not wh["suspicious"]:
                    if "NO_FRAUD" not in verdict_text:
                        verdict_text = "NO_FRAUD: " + verdict_text
            return verdict_text

        if auth and tz and wh:
            if not auth["authorized"] and tz["suspicious"] and wh["suspicious"]:
                return "FRAUD_CONFIRMED: unauthorized requester, off-hours, and new warehouse."
            if auth["authorized"] and not tz["suspicious"] and not wh["suspicious"]:
                return "NO_FRAUD: all checks normal."
        return "INCONCLUSIVE: need more evidence."

    async def _emit_fraud_suspected(
        self,
        case_id: str,
        shipment_id: str,
        requester: str,
        reasoning: list[dict[str, str]],
        evidence: list[dict[str, Any]],
        causation_id: str,
        correlation_id: str,
    ) -> None:
        payload = FraudSuspectedV1(
            case_id=case_id,
            shipment_id=shipment_id,
            suspicious_request_id=f"REQ-{requester}-{uuid4().hex[:8]}",
            reasoning=reasoning + [{"evidence": str(evidence)}],
            confidence=0.92,
            detected_at=datetime.now(timezone.utc),
        )
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.fraud.suspected.v1",
                producer=self.producer_tag,
                correlation_id=correlation_id,
                causation_id=causation_id,
                payload=payload.model_dump(),
            )
        )

    async def _emit_investigation_complete(
        self,
        case_id: str,
        shipment_id: str,
        verdict: str,
        reasoning: list[dict[str, str]],
        evidence: list[dict[str, Any]],
        causation_id: str,
        correlation_id: str,
    ) -> None:
        payload = InvestigationCompleteV1(
            case_id=case_id,
            shipment_id=shipment_id,
            verdict=verdict,  # type: ignore[arg-type]
            reasoning=reasoning + [{"evidence": str(evidence)}],
            confidence=0.75 if verdict == "legitimate" else 0.5,
            completed_at=datetime.now(timezone.utc),
        )
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.investigation.complete.v1",
                producer=self.producer_tag,
                correlation_id=correlation_id,
                causation_id=causation_id,
                payload=payload.model_dump(),
            )
        )

    def llm_cost(self) -> float:
        return self._llm_cost_usd

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "llm_invocations": self._llm_invocations,
            "llm_cost_usd": round(self._llm_cost_usd, 6),
        }
