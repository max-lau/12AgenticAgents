"""Abstract event bus used by every agent in the ensemble."""

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import Any, Optional

from shared.contracts.envelope import EventEnvelope

Handler = Callable[[EventEnvelope], Awaitable[Any]]


class EventBus(ABC):
    """
    Every agent communicates by publishing and subscribing to events.
    No direct agent-to-agent calls.
    """

    @abstractmethod
    async def publish(self, envelope: EventEnvelope) -> None:
        """Publish an event to the bus."""
        ...

    @abstractmethod
    async def subscribe(self, event_type: str, handler: Handler) -> None:
        """Subscribe a handler to a specific event type."""
        ...

    @abstractmethod
    async def replay(
        self,
        correlation_id: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> list[EventEnvelope]:
        """Return a list of past events, optionally filtered."""
        ...

    @abstractmethod
    def dead_letters(self) -> list[EventEnvelope]:
        """Return events that could not be delivered after retries."""
        ...

    @abstractmethod
    def event_count(self) -> int:
        """Total events published to this bus instance."""
        ...
