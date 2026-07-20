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


class Proposer:
    """A single proposer agent inside the War Room."""

    def __init__(self, name: str, strategy: str, preference: str) -> None:
        self.name = name
        self.strategy = strategy
        self.preference = preference

    def propose(self, plan: ReroutePlanV1) -> dict[str, Any]:
        base_cost = plan.estimated_cost_usd
        base_time = plan.estimated_time_hours

        if self.strategy == "rail":
            return {
                "name": self.name,
                "strategy": self.strategy,
                "cost_usd": base_cost * 0.4,
                "time_hours": base_time * 8,
                "risk": "customs bottleneck at rail hub",
                "pitch": "Cheap and reliable for non-perishable cargo.",
            }
        if self.strategy == "air":
            return {
                "name": self.name,
                "strategy": self.strategy,
                "cost_usd": base_cost * 1.5,
                "time_hours": base_time * 1.0,
                "risk": "high cost erodes margin",
                "pitch": "Fastest recovery; protects premium customers.",
            }
        # hybrid
        return {
            "name": self.name,
            "strategy": self.strategy,
            "cost_usd": base_cost * 0.85,
            "time_hours": base_time * 3,
            "risk": "more complex coordination",
            "pitch": "Air for pharma/perishables, rail for standard cargo.",
        }


class Critic:
    """The skeptic in the War Room."""

    @staticmethod
    def critique(proposal: dict[str, Any], plan: ReroutePlanV1) -> dict[str, Any]:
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

        return {"proposal": proposal["strategy"], "score_delta": score, "notes": notes}


class SimonAgent:
    """
    Simon orchestrates a structured debate among proposers and a critic,
    then publishes an aggregated strategy recommendation.
    """

    def __init__(self, bus: EventBus, producer_tag: str = "simon.v1") -> None:
        self.bus = bus
        self.producer_tag = producer_tag
        self.proposers = [
            Proposer("Rail Advocate", "rail", "cost"),
            Proposer("Air Advocate", "air", "speed"),
            Proposer("Hybrid Advocate", "hybrid", "balance"),
        ]
        self.critic = Critic()
        self._stats = {"debates_held": 0}

    async def start(self) -> None:
        await self.bus.subscribe("reroute.plan.v1", self._on_plan)

    async def _on_plan(self, envelope: EventEnvelope) -> None:
        plan = ReroutePlanV1(**envelope.payload)
        recommendation = self._debate(plan)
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

    def _debate(self, plan: ReroutePlanV1) -> StrategyRecommendedV1:
        proposals = [p.propose(plan) for p in self.proposers]
        critiques = [self.critic.critique(p, plan) for p in proposals]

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

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
