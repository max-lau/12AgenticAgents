"""Integration tests for the Sprint 3 Ray-Duke-Simon-Grace flow."""

import asyncio
from datetime import datetime, timezone

from agents.duke import DukeAgent
from agents.grace import GraceAgent
from agents.ray import RayAgent
from agents.sam import SamAgent
from agents.simon import SimonAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisDeclaredV1


def test_sprint3_fraud_investigation_and_approval() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        vera = VeraAgent(bus=bus)
        sam = SamAgent(bus=bus)
        ray = RayAgent(bus=bus)
        duke = DukeAgent(bus=bus)
        simon = SimonAgent(bus=bus)
        grace = GraceAgent(
            bus=bus,
            auto_resolve={
                "fraud_confirmation": "approved",
                "emergency_reroute": "approved",
            },
        )

        for agent in [vera, sam, ray, duke, simon, grace]:
            await agent.start()

        crisis = CrisisDeclaredV1(
            incident_id="INC-SPRINT3-001",
            severity="tier_1",
            port_code="USLAX",
            estimated_duration_hours=72,
            affected_shipment_count=1800,
            declared_at=datetime.now(timezone.utc),
        )
        await bus.publish(
            EventEnvelope(
                event_type="crisis.declared.v1",
                producer="test",
                correlation_id="thread-sprint3",
                payload=crisis.model_dump(),
            )
        )

        # Ray detects fraud.
        frauds = await bus.replay(event_type="fraud.suspected.v1")
        assert len(frauds) == 1
        assert frauds[0].payload["confidence"] >= 0.9

        # Grace raises and auto-resolves approvals.
        approvals = await bus.replay(event_type="approval.resolved.v1")
        assert len(approvals) >= 2

        # Duke generates a reroute plan.
        plans = await bus.replay(event_type="reroute.plan.v1")
        assert len(plans) == 1
        plan = plans[0].payload
        assert plan["estimated_cost_usd"] > 0
        assert len(plan["shipments"]) == 3

        # Tools were invoked in parallel.
        tools = await bus.replay(event_type="tool.invoked.v1")
        assert len(tools) == 3

        # Simon recommends a strategy.
        strategies = await bus.replay(event_type="strategy.recommended.v1")
        assert len(strategies) == 1
        assert 0.0 <= strategies[0].payload["confidence"] <= 1.0

    asyncio.run(_run())
