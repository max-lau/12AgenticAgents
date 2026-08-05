"""Unit tests for Frank — The Archivist."""

import asyncio
import os
import tempfile
from datetime import datetime, timezone

from agents.frank import FrankAgent
from shared.bus.memory_bus import InMemoryEventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisResolvedV1


def test_frank_catalogs_pattern_after_crisis_resolved() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        with tempfile.TemporaryDirectory() as tmpdir:
            catalog_path = os.path.join(tmpdir, "catalog.json")
            frank = FrankAgent(bus=bus, catalog_path=catalog_path)
            await frank.start()

            # Seed a minimal crisis thread: multiple port closures, one crisis.
            for _ in range(3):
                await bus.publish(
                    EventEnvelope(
                        event_type="port.closure.v1",
                        producer="simulator.port_authority",
                        correlation_id="thread-frank",
                        payload={},
                    )
                )
            await bus.publish(
                EventEnvelope(
                    event_type="crisis.declared.v1",
                    producer="sam.v1",
                    correlation_id="thread-frank",
                    payload={},
                )
            )

            resolved = CrisisResolvedV1(
                incident_id="INC-FRANK-001",
                resolution_summary="Resolved.",
                shipments_saved=1000,
                hours_automated=10,
                fraud_loss_prevented_usd=100_000.0,
                ai_cost_usd=500.0,
                resolved_at=datetime.now(timezone.utc),
            )
            await bus.publish(
                EventEnvelope(
                    event_type="crisis.resolved.v1",
                    producer="test",
                    correlation_id="thread-frank",
                    payload=resolved.model_dump(),
                )
            )

            patterns = await bus.replay(event_type="raw.pattern.cataloged.v1")
            assert len(patterns) >= 1
            assert any(
                p.payload["pattern_name"] == "Idempotent Crisis Declaration"
                for p in patterns
            )

            assert frank.stats()["crises_observed"] == 1
            assert frank.stats()["patterns_cataloged"] >= 1

    asyncio.run(_run())


def test_frank_persists_catalog_to_disk() -> None:
    async def _run() -> None:
        bus = InMemoryEventBus()
        with tempfile.TemporaryDirectory() as tmpdir:
            catalog_path = os.path.join(tmpdir, "catalog.json")
            frank = FrankAgent(bus=bus, catalog_path=catalog_path)
            await frank.start()

            for _ in range(2):
                await bus.publish(
                    EventEnvelope(
                        event_type="port.closure.v1",
                        producer="simulator.port_authority",
                        correlation_id="thread-frank-2",
                        payload={},
                    )
                )
            await bus.publish(
                EventEnvelope(
                    event_type="crisis.declared.v1",
                    producer="sam.v1",
                    correlation_id="thread-frank-2",
                    payload={},
                )
            )

            resolved = CrisisResolvedV1(
                incident_id="INC-FRANK-002",
                resolution_summary="Resolved.",
                shipments_saved=500,
                hours_automated=5,
                fraud_loss_prevented_usd=50_000.0,
                ai_cost_usd=300.0,
                resolved_at=datetime.now(timezone.utc),
            )
            await bus.publish(
                EventEnvelope(
                    event_type="crisis.resolved.v1",
                    producer="test",
                    correlation_id="thread-frank-2",
                    payload=resolved.model_dump(),
                )
            )

            assert os.path.exists(catalog_path)
            catalog = frank.catalog()
            assert len(catalog) >= 1
            assert catalog[0]["incident_id"] == "INC-FRANK-002"

    asyncio.run(_run())
