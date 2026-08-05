"""Integration test for the opening-night full-ensemble performance."""

import asyncio
import os
import tempfile
from datetime import datetime, timezone

from agents.duke import DukeAgent
from agents.echo import EchoAgent
from agents.ellie import EllieAgent
from agents.frank import FrankAgent
from agents.grace import GraceAgent
from agents.iris import IrisAgent
from agents.paige import PaigeAgent
from agents.penny import PennyAgent
from agents.ray import RayAgent
from agents.sam import SamAgent
from agents.simon import SimonAgent
from agents.vera import VeraAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisResolvedV1
from shared.knowledge import DocumentStore, load_default_documents
from shared.observability.tracer import Tracer
from simulators.port_authority import simulate_port_closure_burst

from conftest import FakeLLMClient


def test_opening_night_full_ensemble_catalogs_pattern() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="opening-night-test")

        vera = VeraAgent(bus=bus)
        sam = SamAgent(bus=bus)
        iris = IrisAgent(bus=bus, tracer=tracer)
        paige = PaigeAgent(bus=bus, document_store=DocumentStore(load_default_documents()))
        ellie = EllieAgent(bus=bus)
        penny = PennyAgent(bus=bus)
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
        echo = EchoAgent(bus=bus, score_threshold=0.8)
        with tempfile.TemporaryDirectory() as tmpdir:
            catalog_path = os.path.join(tmpdir, "catalog.json")
            frank = FrankAgent(bus=bus, catalog_path=catalog_path)

            cast = [vera, sam, iris, paige, ellie, penny, ray, duke, simon, grace, echo, frank]
            for agent in cast:
                await agent.start()

            # Trigger the crisis narrative.
            burst = simulate_port_closure_burst()
            for envelope in burst:
                await bus.publish(envelope)

            # Use the same business thread as the port closure burst.
            crisis_correlation_id = burst[0].correlation_id

            # Resolve the crisis so Echo and Frank can run.
            resolved = CrisisResolvedV1(
                incident_id="INC-OPENING-001",
                resolution_summary="Resolved in test.",
                shipments_saved=1000,
                hours_automated=20,
                fraud_loss_prevented_usd=800_000.0,
                ai_cost_usd=3_000.0,
                resolved_at=datetime.now(timezone.utc),
            )
            await bus.publish(
                EventEnvelope(
                    event_type="raw.crisis.resolved.v1",
                    producer="test",
                    correlation_id=crisis_correlation_id,
                    payload=resolved.model_dump(),
                )
            )

            patterns = await bus.replay(event_type="pattern.cataloged.v1")
            assert len(patterns) >= 1
            assert any(
                p.payload["participating_agents"]
                for p in patterns
            )

            catalog = frank.catalog()
            assert len(catalog) >= 1

    asyncio.run(_run())


def test_opening_night_runs_with_mocked_real_llm_client() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        tracer = Tracer(service_name="opening-night-llm-test")

        fake_llm = FakeLLMClient(
            response_text=(
                "FRAUD_CONFIRMED: unauthorized requester, off-hours, new warehouse. "
                "PITCH: Use the hybrid strategy. RISK: More complex coordination."
            ),
        )

        vera = VeraAgent(bus=bus)
        sam = SamAgent(bus=bus)
        iris = IrisAgent(bus=bus, tracer=tracer)
        paige = PaigeAgent(
            bus=bus,
            document_store=DocumentStore(load_default_documents()),
            llm_client=fake_llm,
        )
        ellie = EllieAgent(bus=bus)
        penny = PennyAgent(bus=bus)
        ray = RayAgent(bus=bus, llm_client=fake_llm)
        duke = DukeAgent(bus=bus)
        simon = SimonAgent(bus=bus, llm_client=fake_llm)
        grace = GraceAgent(
            bus=bus,
            auto_resolve={
                "fraud_confirmation": "approved",
                "emergency_reroute": "approved",
            },
        )
        echo = EchoAgent(bus=bus, score_threshold=0.8)
        with tempfile.TemporaryDirectory() as tmpdir:
            catalog_path = os.path.join(tmpdir, "catalog.json")
            frank = FrankAgent(bus=bus, catalog_path=catalog_path)

            cast = [vera, sam, iris, paige, ellie, penny, ray, duke, simon, grace, echo, frank]
            for agent in cast:
                await agent.start()

            burst = simulate_port_closure_burst()
            for envelope in burst:
                await bus.publish(envelope)

            crisis_correlation_id = burst[0].correlation_id
            resolved = CrisisResolvedV1(
                incident_id="INC-OPENING-LLM",
                resolution_summary="Resolved in test with LLM.",
                shipments_saved=1000,
                hours_automated=20,
                fraud_loss_prevented_usd=800_000.0,
                ai_cost_usd=3_000.0,
                resolved_at=datetime.now(timezone.utc),
            )
            await bus.publish(
                EventEnvelope(
                    event_type="raw.crisis.resolved.v1",
                    producer="test",
                    correlation_id=crisis_correlation_id,
                    payload=resolved.model_dump(),
                )
            )

            patterns = await bus.replay(event_type="pattern.cataloged.v1")
            assert len(patterns) >= 1
            assert fake_llm.calls

    asyncio.run(_run())
