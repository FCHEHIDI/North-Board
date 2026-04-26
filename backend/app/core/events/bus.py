"""Internal domain event bus — in-process pub/sub with Redis Streams persistence.

Architecture:
  - Synchronous handlers run in-process (zero latency)
  - All events are also published to Redis Streams for async consumers
    (notifications, audit log projection, analytics pipeline)
"""
import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

# Type alias for async event handlers
EventHandler = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


@dataclass
class DomainEvent:
    """Base domain event.

    Attributes:
        event_type: Dot-separated event type, e.g. 'invoice.created'.
        tenant_id: Tenant that owns this event.
        payload: Event data dictionary.
        event_id: Auto-generated UUID.
        occurred_at: UTC timestamp of event creation.
    """

    event_type: str
    tenant_id: str
    payload: dict[str, Any]
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        """Serialize event to dictionary for Redis Streams.

        Returns:
            Flat dictionary with string values (Redis requirement).
        """
        import json
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "tenant_id": self.tenant_id,
            "occurred_at": self.occurred_at.isoformat(),
            "payload": json.dumps(self.payload),
        }


class EventBus:
    """In-process event bus with Redis Streams persistence.

    Usage:
        bus = EventBus()
        bus.subscribe("invoice.created", handle_invoice_created)
        await bus.publish(DomainEvent("invoice.created", tenant_id, {...}))
    """

    REDIS_STREAM_KEY = "northledger:events"
    STREAM_MAXLEN = 100_000  # Keep last 100k events in stream

    def __init__(self) -> None:
        """Initialize event bus with empty handler registry."""
        self._handlers: dict[str, list[EventHandler]] = {}
        self._redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        """Connect to Redis Streams backend.

        Raises:
            ConnectionError: If Redis is unreachable.
        """
        self._redis = aioredis.from_url(str(settings.REDIS_URL), decode_responses=True)
        await self._redis.ping()
        logger.info("EventBus connected to Redis Streams")

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.aclose()

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        """Register a handler for a given event type.

        Args:
            event_type: Event type to listen for (exact match or wildcard '*').
            handler: Async callable that receives the event payload dict.
        """
        self._handlers.setdefault(event_type, []).append(handler)
        logger.debug("EventBus: subscribed %s → %s", event_type, handler.__name__)

    async def publish(self, event: DomainEvent) -> None:
        """Publish a domain event — runs handlers and persists to Redis.

        Args:
            event: The domain event to publish.
        """
        logger.info(
            "EventBus: publishing %s tenant=%s id=%s",
            event.event_type, event.tenant_id, event.event_id,
        )

        # 1. Run in-process handlers
        handlers = (
            self._handlers.get(event.event_type, [])
            + self._handlers.get("*", [])
        )
        if handlers:
            await asyncio.gather(
                *[h(event.payload) for h in handlers],
                return_exceptions=True,
            )

        # 2. Persist to Redis Streams
        if self._redis:
            try:
                await self._redis.xadd(
                    self.REDIS_STREAM_KEY,
                    event.to_dict(),
                    maxlen=self.STREAM_MAXLEN,
                    approximate=True,
                )
            except Exception as exc:
                logger.error("EventBus: Redis write failed: %s", exc)


# Singleton instance — injected via FastAPI dependency
event_bus = EventBus()
