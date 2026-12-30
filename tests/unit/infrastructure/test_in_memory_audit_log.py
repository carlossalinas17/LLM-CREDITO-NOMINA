"""The audit log in memory keeps the newest entries, so a process that stays up does not grow."""

from app.core.ports import AuditEntry
from app.core.review import ReviewStatus
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog


def entry(number: int) -> AuditEntry:
    return AuditEntry(f"{number:064x}", ReviewStatus.ACCEPTED, (), 0, ())


def numbers(log: InMemoryAuditLog) -> list[int]:
    return [int(kept.document_id, 16) for kept in log.entries]


def test_a_full_log_drops_its_oldest_entry() -> None:
    log = InMemoryAuditLog(max_entries=2)

    for number in (1, 2):
        log.record(entry(number))
    assert numbers(log) == [1, 2]
    log.record(entry(3))

    assert numbers(log) == [2, 3]


def test_the_log_of_the_demo_keeps_a_thousand_entries() -> None:
    log = InMemoryAuditLog()

    for number in range(1_001):
        log.record(entry(number))

    assert numbers(log) == list(range(1, 1_001))
