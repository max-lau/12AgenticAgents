"""Redis-backed event bus for Stage 2 / production deployments."""

from collections.abc import Awaitable, Callable
from typing import Any, Optional

from shared.bus.base import EventBus, Handler
from shared.contracts.envelope import EventEnvelope


class RedisEventBus(EventBus):
    """
    Placeholder Redis Streams implementation.

    In Stage 2 this connects to Redis Streams for persistence,
    consumer groups, and replay. For now it raises on use so the
    in-memory bus is selected explicitly.
    """

    def __init__(self, redis_url: str = "redis://localhost:6379") -> None:
        self.redis_url = redis_url

    async def publish(self, envelope: EventEnvelope) -> None:
        raise NotImplementedError("Redis bus is a Stage 2 placeholder.")

    async def subscribe(self, event_type: str, handler: Handler) -> None:
        raise NotImplementedError("Redis bus is a Stage 2 placeholder.")

    async def replay(
        self,
        correlation_id: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> list[EventEnvelope]:
        raise NotImplementedError("Redis bus is a Stage 2 placeholder.")

    def dead_letters(self) -> list[EventEnvelope]:
        return []

    def event_count(self) -> int:
        return 0
