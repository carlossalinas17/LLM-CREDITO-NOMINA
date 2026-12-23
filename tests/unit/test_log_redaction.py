"""No data of a receipt reaches a log, an error or the audit log, even when a step fails."""

import hashlib
import traceback
from collections.abc import Sequence

import pytest

from app.core.analyze_receipt import AnalysisFailed, AnalyzeReceipt
from app.core.document import DocumentText
from app.core.ports import AuditEntry
from app.core.receipt import FieldName, RawExtraction
from app.core.review import Finding
from app.core.validation import default_rules
from app.core.validation.rule import RuleContext
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.settings import CAPACITY_POLICY
from tests.fakes import FakeExtractor, FakeReader
from tests.receipts import CLEAN_EXTRACTION, CLEAN_RECEIPT, SOURCE_TEXT, printing

CONTENT = b"%PDF synthetic"
DOCUMENT_ID = hashlib.sha256(CONTENT).hexdigest()
CANARIES = (
    "ZUVANDRI",
    "ZUQX850230AB4",
    "ZUQX850230HDFRRL07",
    "10,000.00",
    "1000000",  # the same amount in cents
    "NETO A PAGAR",
)
LEAK = f"{SOURCE_TEXT} {CLEAN_RECEIPT}"


def leaked(text: str) -> list[str]:
    return [canary for canary in CANARIES if canary in text]


class Faulty:
    """Any port or rule, failing with an error that repeats the whole receipt."""

    def read(self, content: bytes) -> DocumentText:
        raise ValueError(LEAK)

    def extract(self, document: DocumentText) -> RawExtraction:
        raise ValueError(LEAK)

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        raise ValueError(LEAK)

    def record(self, entry: AuditEntry) -> None:
        raise ValueError(LEAK)


@pytest.mark.parametrize("step", ["reader", "extractor", "rule", "audit log"])
def test_a_failure_leaves_only_the_document_id_and_the_exception_type(
    step: str, caplog: pytest.LogCaptureFixture
) -> None:
    assert leaked(LEAK) == list(CANARIES)
    use_case = AnalyzeReceipt(
        Faulty() if step == "reader" else FakeReader(DocumentText(SOURCE_TEXT)),
        Faulty() if step == "extractor" else FakeExtractor(CLEAN_EXTRACTION),
        [Faulty()] if step == "rule" else default_rules(),
        CAPACITY_POLICY,
        Faulty() if step == "audit log" else InMemoryAuditLog(),
    )

    with pytest.raises(AnalysisFailed) as failure:
        use_case.execute(CONTENT)

    shown = "".join(traceback.format_exception(failure.value))
    for text in (caplog.text, shown):
        assert DOCUMENT_ID in text
        assert "ValueError" in text
        assert leaked(text) == []
    # The original error, with its message, is not reachable from the one raised.
    assert failure.value.__context__ is None


def test_the_audit_log_of_a_receipt_in_review_holds_none_of_its_data() -> None:
    audit = InMemoryAuditLog()
    use_case = AnalyzeReceipt(
        FakeReader(DocumentText(SOURCE_TEXT)),
        FakeExtractor(printing(FieldName.NET_PAY, "10,000.0O")),
        default_rules(),
        CAPACITY_POLICY,
        audit,
    )

    use_case.execute(CONTENT)

    assert DOCUMENT_ID in repr(audit.entries)
    assert "unparsed_value" in repr(audit.entries)
    assert leaked(repr(audit.entries)) == []
