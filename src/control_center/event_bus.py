"""Event bus headless (senza Qt) per il Control Center.

Pub/sub sincrono e thread-safe. I topic sono stringhe gerarchiche
(``cycle.phase.started``); si possono sottoscrivere un topic esatto, un prefisso
con wildcard finale (``cycle.*``) oppure ``*`` per tutto.

Gli errori negli handler non interrompono mai il publisher: vengono loggati e
contati in ``stats()["handler_errors"]``.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger(__name__)

Handler = Callable[["Event"], None]


@dataclass(frozen=True)
class Event:
    topic: str
    payload: Any = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {"topic": self.topic, "payload": self.payload, "timestamp": self.timestamp}


class EventBus:
    """Bus eventi in-process."""

    def __init__(self, history_size: int = 200) -> None:
        self._lock = threading.RLock()
        self._subscribers: list[tuple[str, Handler]] = []
        self._history: deque[Event] = deque(maxlen=max(1, int(history_size)))
        self._published = 0
        self._handler_errors = 0

    @staticmethod
    def _matches(pattern: str, topic: str) -> bool:
        if pattern == "*" or pattern == topic:
            return True
        if pattern.endswith(".*"):
            prefix = pattern[:-2]
            return topic == prefix or topic.startswith(prefix + ".")
        return False

    def subscribe(self, pattern: str, handler: Handler) -> Callable[[], None]:
        """Registra ``handler``; restituisce la funzione per annullare la sottoscrizione."""
        if not pattern or not callable(handler):
            raise ValueError("pattern non vuoto e handler richiamabile sono obbligatori")
        entry = (pattern, handler)
        with self._lock:
            self._subscribers.append(entry)

        def unsubscribe() -> None:
            with self._lock:
                if entry in self._subscribers:
                    self._subscribers.remove(entry)

        return unsubscribe

    def publish(self, topic: str, payload: Any = None) -> Event:
        if not topic:
            raise ValueError("topic non può essere vuoto")
        event = Event(topic=topic, payload=payload)
        with self._lock:
            self._history.append(event)
            self._published += 1
            targets = [h for p, h in self._subscribers if self._matches(p, topic)]
        for handler in targets:
            try:
                handler(event)
            except Exception:  # noqa: BLE001 - un handler non deve rompere il publisher
                with self._lock:
                    self._handler_errors += 1
                logger.exception("Handler fallito per il topic '%s'", topic)
        return event

    def history(self, limit: int | None = None, topic: str | None = None) -> list[Event]:
        with self._lock:
            items = [e for e in self._history if topic is None or self._matches(topic, e.topic)]
        if limit is not None:
            items = items[-max(0, limit):] if limit > 0 else []
        return items

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "subscribers": len(self._subscribers),
                "published": self._published,
                "handler_errors": self._handler_errors,
                "history": len(self._history),
            }

    def ping(self) -> bool:
        """Verifica round-trip: pubblica un evento e controlla che arrivi a un handler."""
        seen: list[Event] = []
        unsubscribe = self.subscribe("control_center.ping", seen.append)
        try:
            self.publish("control_center.ping")
        finally:
            unsubscribe()
        return bool(seen)
