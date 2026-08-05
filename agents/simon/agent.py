"""Simon — The War Room.

Multi-Agent Debate System: proposers argue strategies, a critic attacks
each one, structured voting selects a winner, and an aggregator
synthesizes the final recommendation with a minority report.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import ReroutePlanV1, StrategyRecommendedV1
from shared.llm import LLMClient


class Proposer:
    """A single proposer agent inside the War Room."""

    def __init__(
        self,
        name: str,
        strategy: str,
        preference: str,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.name = name
        self.strategy = strategy
        self.preference = preference
        self.llm_client = llm_client

    async def propose(self, plan: ReroutePlanV1) -> dict[str, Any]:
        base_cost = plan.estimated_cost_usd
        base_time = plan.estimated_time_hours

        if self.strategy == "rail":
            pitch, risk = await self._generate_pitch(
                plan,
                "advocate routing most cargo by rail to reduce cost",
            )
            return {
                "name": self.name,
                "strategy": self.strategy,
                "cost_usd": base_cost * 0.4,
                "time_hours": base_time * 8,
                "risk": risk or "customs bottleneck at rail hub",
                "pitch": pitch or "Cheap and reliable for non-perishable cargo.",
            }
        if self.strategy == "air":
            pitch, risk = await self._generate_pitch(
                plan,
                "advocate routing all cargo by air for speed",
            )
            return {
                "name": self.name,
                "strategy": self.strategy,
                "cost_usd": base_cost * 1.5,
                "time_hours": base_time * 1.0,
                "risk": risk or "high cost erodes margin",
                "pitch": pitch or "Fastest recovery; protects premium customers.",
            }
        # hybrid
        pitch, risk = await self._generate_pitch(
            plan,
            "advocate a hybrid strategy: air for urgent cargo, rail for the rest",
        )
        return {
            "name": self.name,
            "strategy": self.strategy,
            "cost_usd": base_cost * 0.85,
            "time_hours": base_time * 3,
            "risk": risk or "more complex coordination",
            "pitch": pitch or "Air for pharma/perishables, rail for standard cargo.",
        }

    async def _generate_pitch(
        self,
        plan: ReroutePlanV1,
        stance: str,
    ) -> tuple[str | None, str | None]:
        if self.llm_client is None:
            return None, None

        prompt = (
            f"A port closure has disrupted shipments. A reroute plan estimates "
            f"${plan.estimated_cost_usd:,.2f} and {plan.estimated_time_hours} hours. "
            f"You are the {self.name} and you {stance}. "
            "Write a one-sentence pitch and a one-sentence risk. "
            "Format exactly as:\nPITCH: ...\nRISK: ..."
        )
        llm_result = await self.llm_client.generate(
            prompt=prompt,
            system="You are a concise supply-chain strategist in a war-room debate.",
            model="expensive",
        )
        text = llm_result.text
        pitch = None
        risk = None
        for line in text.splitlines():
            if line.startswith("PITCH:"):
                pitch = line.replace("PITCH:", "").strip()
            elif line.startswith("RISK:"):
                risk = line.replace("RISK:", "").strip()
        return pitch, risk


class Critic:
    """The skeptic in the War Room."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    async def critique(self, proposal: dict[str, Any], plan: ReroutePlanV1) -> dict[str, Any]:
        score = 0.0
        notes = []

        if proposal["strategy"] == "rail":
            if plan.estimated_time_hours > 4:
                notes.append("Too slow for pharma and perishables.")
                score -= 0.3
            else:
                notes.append("Acceptable for this disruption duration.")
                score += 0.1
        elif proposal["strategy"] == "air":
            if proposal["cost_usd"] > 1_000_000:
                notes.append("Cost exceeds prudent emergency threshold.")
                score -= 0.2
            notes.append("Best customer outcome but expensive.")
            score += 0.2
        else:  # hybrid
            notes.append("Balances cost and speed; pre-file customs for rail leg.")
            score += 0.3

        if self.llm_client is not None:
            prompt = (
                f"Proposal: {proposal['name']} argues for {proposal['strategy']} "
                f"with pitch: '{proposal['pitch']}' and risk: '{proposal['risk']}'. "
                f"Plan cost: ${plan.estimated_cost_usd:,.2f}, time: {plan.estimated_time_hours}h. "
                "Add one sharp critique sentence."
            )
            llm_result = await self.llm_client.generate(
                prompt=prompt,
                system="You are a skeptical war-room critic. Be concise.",
                model="expensive",
            )
            notes.append(llm_result.text.strip())

        return {"proposal": proposal["strategy"], "score_delta": score, "notes": notes}


class SimonAgent:
    """
    Simon orchestrates a structured debate among proposers and a critic,
    then publishes an aggregated strategy recommendation.
    """

    def __init__(
        self,
        bus: EventBus,
        producer_tag: str = "simon.v1",
        llm_client: LLMClient | None = None,
    ) -> None:
        self.bus = bus
        self.producer_tag = producer_tag
        self.llm_client = llm_client
        self.proposers = [
            Proposer("Rail Advocate", "rail", "cost", llm_client=llm_client),
            Proposer("Air Advocate", "air", "speed", llm_client=llm_client),
            Proposer("Hybrid Advocate", "hybrid", "balance", llm_client=llm_client),
        ]
        self.critic = Critic(llm_client=llm_client)
        self._stats = {"debates_held": 0}
        self._llm_cost_usd = 0.0
        self._llm_invocations = 0

    async def start(self) -> None:
        await self.bus.subscribe("reroute.plan.v1", self._on_plan)

    async def _on_plan(self, envelope: EventEnvelope) -> None:
        plan = ReroutePlanV1(**envelope.payload)
        recommendation = await self._debate(plan)
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.strategy.recommended.v1",
                producer=self.producer_tag,
                correlation_id=envelope.correlation_id,
                causation_id=envelope.event_id,
                payload=recommendation.model_dump(),
            )
        )
        self._stats["debates_held"] += 1

    async def _debate(self, plan: ReroutePlanV1) -> StrategyRecommendedV1:
        proposals = [await p.propose(plan) for p in self.proposers]
        critiques = [await self.critic.critique(p, plan) for p in proposals]

        # Score each proposal: lower cost/time is better, plus critic score.
        scored = []
        for proposal, critique in zip(proposals, critiques):
            cost_score = 1.0 / (1.0 + proposal["cost_usd"] / 10_000)
            time_score = 1.0 / (1.0 + proposal["time_hours"])
            total = cost_score + time_score + critique["score_delta"]
            scored.append({**proposal, "score": total, "critique": critique})

        scored.sort(key=lambda x: x["score"], reverse=True)
        winner = scored[0]
        runner_up = scored[1] if len(scored) > 1 else None

        minority_report = None
        if runner_up:
            minority_report = (
                f"{runner_up['name']} argued for {runner_up['strategy']}: "
                f"{runner_up['pitch']}"
            )

        confidence = min(1.0, 0.5 + (winner["score"] - (runner_up["score"] if runner_up else 0)) / 2)

        return StrategyRecommendedV1(
            debate_id=str(uuid4()),
            incident_id=plan.incident_id,
            recommendation=f"{winner['strategy'].upper()}: {winner['pitch']}",
            confidence=round(confidence, 3),
            minority_report=minority_report,
            generated_at=datetime.now(timezone.utc),
        )

    def llm_cost(self) -> float:
        # Aggregate costs from proposers and critic are already tracked by
        # direct usage; this slot is for future central tracking.
        return self._llm_cost_usd

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "llm_invocations": self._llm_invocations,
            "llm_cost_usd": round(self._llm_cost_usd, 6),
        }
