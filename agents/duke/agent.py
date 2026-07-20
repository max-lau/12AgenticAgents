"""Duke — The Conductor.

Multi-Tool Orchestrator: dynamic tool registry, capability-based routing,
permission scoping, parallel execution, and conflict resolution.
"""

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable
from uuid import uuid4

from shared.bus.base import EventBus
from shared.contracts.envelope import EventEnvelope
from shared.contracts.events import CrisisDeclaredV1, ReroutePlanV1, ToolInvokedV1


@dataclass
class Tool:
    name: str
    capabilities: set[str]
    required_permission: str
    cost_usd: float
    handler: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class ToolRegistry:
    """Dynamic registry of tools available to Duke."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def find_by_capability(self, capability: str) -> list[Tool]:
        return [t for t in self._tools.values() if capability in t.capabilities]

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)


class DukeAgent:
    """
    Duke coordinates the rerouting workflow across carriers, customs,
    warehouses, finance, and customer notifications.
    """

    def __init__(
        self,
        bus: EventBus,
        registry: ToolRegistry | None = None,
        permissions: set[str] | None = None,
        producer_tag: str = "duke.v1",
    ) -> None:
        self.bus = bus
        self.registry = registry or self._default_registry()
        self.permissions = permissions or {
            "carrier:quote",
            "customs:precheck",
            "warehouse:book",
            "notify:send",
            "finance:hold",
        }
        self.producer_tag = producer_tag
        self._stats = {"plans_generated": 0, "tools_invoked": 0, "conflicts_resolved": 0}

    async def start(self) -> None:
        await self.bus.subscribe("crisis.declared.v1", self._on_crisis)

    async def _on_crisis(self, envelope: EventEnvelope) -> None:
        crisis = CrisisDeclaredV1(**envelope.payload)
        plan = await self._build_reroute_plan(crisis, envelope.event_id)
        await self.bus.publish(
            EventEnvelope(
                event_type="raw.reroute.plan.v1",
                producer=self.producer_tag,
                correlation_id=envelope.correlation_id,
                causation_id=envelope.event_id,
                payload=plan.model_dump(),
            )
        )
        self._stats["plans_generated"] += 1

    async def _build_reroute_plan(
        self,
        crisis: CrisisDeclaredV1,
        causation_id: str,
    ) -> ReroutePlanV1:
        # Objective: reroute affected shipments.
        # Decompose into parallel workstreams.
        shipments = self._affected_shipments(crisis.port_code)

        # Run independent branches in parallel.
        branches = [
            self._invoke_tool("carrier_quote", {"shipments": shipments, "mode": "air"}, causation_id),
            self._invoke_tool("customs_check", {"shipments": shipments, "destination": "USNYC"}, causation_id),
            self._invoke_tool("warehouse_book", {"shipments": shipments}, causation_id),
        ]
        results = await asyncio.gather(*branches)

        # Conflict resolution: perishables/pharma get priority if capacity is tight.
        resolved_shipments = self._resolve_conflicts(shipments, results)

        total_cost = sum(r.get("cost_usd", 0) for r in results)
        total_time = max((r.get("time_hours", 0) for r in results), default=0)

        return ReroutePlanV1(
            plan_id=f"PLAN-{crisis.incident_id}",
            incident_id=crisis.incident_id,
            shipments=resolved_shipments,
            estimated_cost_usd=total_cost,
            estimated_time_hours=total_time,
            generated_at=datetime.now(timezone.utc),
        )

    async def _invoke_tool(
        self,
        tool_name: str,
        input_data: dict[str, Any],
        causation_id: str,
    ) -> dict[str, Any]:
        tool = self.registry.get(tool_name)
        if tool is None:
            return {"tool": tool_name, "error": "Tool not found"}
        if tool.required_permission not in self.permissions:
            return {"tool": tool_name, "error": f"Missing permission: {tool.required_permission}"}

        start = time.perf_counter()
        output = await tool.handler(input_data)
        latency_ms = (time.perf_counter() - start) * 1000.0
        self._stats["tools_invoked"] += 1

        invocation_event = EventEnvelope(
            event_type="raw.tool.invoked.v1",
            producer=self.producer_tag,
            correlation_id=f"tool-{tool_name}-{uuid4().hex[:8]}",
            causation_id=causation_id,
            payload=ToolInvokedV1(
                invocation_id=str(uuid4()),
                tool_name=tool_name,
                agent=self.producer_tag,
                input=input_data,
                output=output,
                latency_ms=latency_ms,
                invoked_at=datetime.now(timezone.utc),
            ).model_dump(),
        )
        await self.bus.publish(invocation_event)
        return output

    def _resolve_conflicts(
        self,
        shipments: list[dict[str, Any]],
        results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Apply priority rules when two shipments compete for the same resource."""
        # Staged conflict: assume only 2 air slots available.
        priority_order = {"pharma": 0, "perishable": 1, "high_value": 2, "standard": 3}
        sorted_shipments = sorted(
            shipments,
            key=lambda s: priority_order.get(s["cargo_class"], 9),
        )
        air_slots = 2
        assigned = 0
        resolved = []
        for shipment in sorted_shipments:
            if shipment["cargo_class"] in {"pharma", "perishable"} and assigned < air_slots:
                shipment["air_slot_assigned"] = True
                assigned += 1
            else:
                shipment["air_slot_assigned"] = False
            resolved.append(shipment)
        if assigned >= air_slots:
            self._stats["conflicts_resolved"] += 1
        return resolved

    @staticmethod
    def _affected_shipments(port_code: str) -> list[dict[str, Any]]:
        # Staged data; in production this comes from the ERP event.
        return [
            {"shipment_id": "SHP-1001", "cargo_class": "pharma", "priority_tier": "critical", "value_usd": 1_200_000},
            {"shipment_id": "SHP-1002", "cargo_class": "standard", "priority_tier": "normal", "value_usd": 45_000},
            {"shipment_id": "SHP-1003", "cargo_class": "perishable", "priority_tier": "high", "value_usd": 180_000},
        ]

    @staticmethod
    def _default_registry() -> ToolRegistry:
        registry = ToolRegistry()

        async def carrier_quote(input_data: dict[str, Any]) -> dict[str, Any]:
            return {
                "tool": "carrier_quote",
                "mode": input_data.get("mode", "air"),
                "cost_usd": 18_500,
                "time_hours": 1,
                "quotes": len(input_data.get("shipments", [])),
            }

        async def customs_check(input_data: dict[str, Any]) -> dict[str, Any]:
            return {
                "tool": "customs_check",
                "destination": input_data.get("destination", "USNYC"),
                "cost_usd": 500,
                "time_hours": 0.5,
                "clear": True,
            }

        async def warehouse_book(input_data: dict[str, Any]) -> dict[str, Any]:
            return {
                "tool": "warehouse_book",
                "cost_usd": 1_200,
                "time_hours": 2,
                "bookings": len(input_data.get("shipments", [])),
            }

        registry.register(Tool(
            name="carrier_quote",
            capabilities={"quote", "carrier"},
            required_permission="carrier:quote",
            cost_usd=0.0,
            handler=carrier_quote,
        ))
        registry.register(Tool(
            name="customs_check",
            capabilities={"customs", "clearance"},
            required_permission="customs:precheck",
            cost_usd=0.0,
            handler=customs_check,
        ))
        registry.register(Tool(
            name="warehouse_book",
            capabilities={"warehouse", "booking"},
            required_permission="warehouse:book",
            cost_usd=0.0,
            handler=warehouse_book,
        ))
        return registry

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)
