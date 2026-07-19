"""CRM simulator — staged backend for customer data."""

from shared.contracts.entities import Customer


class CRMSimulator:
    """Stub customer relationship management system."""

    def __init__(self) -> None:
        self._customers: dict[str, Customer] = {
            "CUST-42": Customer(
                customer_id="CUST-42",
                name="Nova Pharma",
                tier="platinum",
                preferences={"temperature_sensitive": True, "fallback_mode": "air"},
                escalation_contacts=[{"name": "Dr. Elena Voss", "email": "elena@novapharma.example"}],
            ),
            "CUST-7": Customer(
                customer_id="CUST-7",
                name="Midwest Imports",
                tier="silver",
                preferences={"notifications": "email"},
                escalation_contacts=[{"name": "Tom Reed", "email": "tom@midwest.example"}],
            ),
        }

    def get_customer(self, customer_id: str) -> Customer | None:
        return self._customers.get(customer_id)
