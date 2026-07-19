"""In-memory event bus for local development and solo sprint demos."""

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any, Optional

from shared.bus.base import EventBus, Handler
from shared.contracts.envelope import EventEnvelope

Handler = Callable[[EventEnvelope], Awaitable[Any]]


class InMemoryEventBus(EventBus):
    """
    Lightweight event bus that runs entirely in process.

    Supports:
    - publish/subscribe by exact event_type
    - full event log for replay
    - dead-letter capture for failed handlers
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Handler]] = defaultdict(list)
        self._event_log: list[EventEnvelope] = []
        self._dead_letters: list[EventEnvelope] = []

    async def publish(self, envelope: EventEnvelope) -> None:
        self._event_log.append(envelope)
        handlers = self._subscribers.get(envelope.event_type, [])
        if not handlers:
            return
        results = await asyncio.gather(
            *[self._safe_invoke(handler, envelope) for handler in handlers],
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, Exception):
                # Capture failures in dead-letter for observability.
                self._dead_letters.append(envelope)

    async def _safe_invoke(self, handler: Handler, envelope: EventEnvelope) -> Any:
        return await handler(envelope)

    async def subscribe(self, event_type: str, handler: Handler) -> None:
        self._subscribers[event_type].append(handler)

    async def replay(
        self,
        correlation_id: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> list[EventEnvelope]:
        events = self._event_log
        if correlation_id:
            events = [e for e in events if e.correlation_id == correlation_id]
        if event_type:
            events = [e for e in events if e.event_type == event_type]
        return events

    def dead_letters(self) -> list[EventEnvelope]:
        return list(self._dead_letters)

    def event_count(self) -> int:
        return len(self._event_log)
