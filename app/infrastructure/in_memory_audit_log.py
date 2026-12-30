"""Audit log kept in memory: for local runs and tests, lost when the process ends."""

from collections import deque

from app.core.ports import AuditEntry


class InMemoryAuditLog:
    """Keeps the newest entries only, so a process that stays up does not grow."""

    def __init__(self, max_entries: int = 1_000) -> None:
        self._entries: deque[AuditEntry] = deque(maxlen=max_entries)

    @property
    def entries(self) -> tuple[AuditEntry, ...]:
        """Every entry that is kept, oldest first."""
        return tuple(self._entries)

    def record(self, entry: AuditEntry) -> None:
        self._entries.append(entry)
