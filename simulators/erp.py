"""ERP simulator — staged backend for shipment and incident data."""

from datetime import datetime, timezone

from shared.contracts.entities import Incident, Shipment


class ERPSimulator:
    """Stub enterprise resource planning system."""

    def __init__(self) -> None:
        self._shipments: dict[str, Shipment] = {
            "SHP-1001": Shipment(
                shipment_id="SHP-1001",
                cargo_class="pharma",
                origin_port="USLAX",
                destination_port="USNYC",
                status="in_transit",
                value_usd=1_200_000,
                priority_tier="critical",
                customer_id="CUST-42",
            ),
            "SHP-1002": Shipment(
                shipment_id="SHP-1002",
                cargo_class="standard",
                origin_port="USLAX",
                destination_port="USMIA",
                status="in_transit",
                value_usd=45_000,
                priority_tier="normal",
                customer_id="CUST-7",
            ),
        }

    def get_shipments(self, port_code: str | None = None) -> list[Shipment]:
        shipments = list(self._shipments.values())
        if port_code:
            shipments = [s for s in shipments if s.origin_port == port_code or s.destination_port == port_code]
        return shipments

    def count_affected(self, port_code: str) -> int:
        return len([s for s in self._shipments.values() if s.origin_port == port_code or s.destination_port == port_code])

    def create_incident(self, port_code: str, severity: str) -> Incident:
        affected = [s.shipment_id for s in self.get_shipments(port_code)]
        return Incident(
            incident_id=f"INC-{port_code}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
            severity=severity,  # type: ignore[arg-type]
            port_code=port_code,
            status="open",
            affected_shipments=affected,
            opened_at=datetime.now(timezone.utc),
        )
