"""Audit log kept in memory: for local runs and tests, lost when the process ends."""

from app.core.ports import AuditEntry


class InMemoryAuditLog:
    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []

    @property
    def entries(self) -> tuple[AuditEntry, ...]:
        """Every entry, oldest first."""
        return tuple(self._entries)

    def record(self, entry: AuditEntry) -> None:
        self._entries.append(entry)
