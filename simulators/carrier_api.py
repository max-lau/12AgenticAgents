"""Carrier API simulator — staged backend for reroute quotes and bookings."""

from datetime import datetime, timezone
from typing import Any

from shared.contracts.entities import Shipment


class CarrierSimulator:
    """Stub carrier API. Returns canned quotes and booking responses."""

    def __init__(self) -> None:
        self._routes: dict[str, dict[str, Any]] = {
            "USLAX->USNYC": {"mode": "rail", "cost_usd": 4200, "transit_days": 8},
            "USLAX->USNYC_air": {"mode": "air", "cost_usd": 18500, "transit_days": 1},
        }

    def quote(self, shipment: Shipment, mode: str = "rail") -> dict[str, Any]:
        key = f"{shipment.origin_port}->{shipment.destination_port}"
        route = self._routes.get(f"{key}_{mode}") or self._routes.get(key)
        if not route:
            return {"error": "No route available", "mode": mode}
        return {
            "shipment_id": shipment.shipment_id,
            "route": key,
            **route,
            "quoted_at": datetime.now(timezone.utc).isoformat(),
        }

    def book(self, shipment_id: str, route: str) -> dict[str, Any]:
        return {
            "shipment_id": shipment_id,
            "route": route,
            "status": "booked",
            "booking_reference": f"BK-{shipment_id[-6:]}",
            "booked_at": datetime.now(timezone.utc).isoformat(),
        }
