"""The use case: from the bytes of a document to its review outcome and capacity."""

import hashlib
from collections.abc import Sequence
from dataclasses import replace

import pytest

from app.core.analyze_receipt import AnalyzeReceipt, ReceiptAnalysis
from app.core.capacity import CapacityCalculated, CapacityWithheld, WithheldReason
from app.core.document import DocumentText
from app.core.money import Money
from app.core.ports import (
    AuditEntry,
    ExtractionRejected,
    ReadFailure,
    ReadFailureCode,
    RejectionCode,
)
from app.core.receipt import (
    REQUIRED_FIELDS,
    FieldName,
    RawExtraction,
    ReferenceReceipt,
    ReferenceUnreadable,
)
from app.core.review import Finding, ReviewOutcome, ReviewReason, ReviewStatus
from app.core.validation import default_rules
from app.core.validation.rule import RuleContext, ValidationRule
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.settings import CAPACITY_POLICY
from tests.fakes import FakeExtractor, FakeReader
from tests.receipts import (
    CLEAN_EXTRACTION,
    CLEAN_RECEIPT,
    CLEAN_REFERENCE,
    SOURCE_TEXT,
    printing,
)

SOURCE = DocumentText(SOURCE_TEXT)
CONTENT = b"%PDF synthetic"
DOCUMENT_ID = hashlib.sha256(CONTENT).hexdigest()
REJECTED = ExtractionRejected(RejectionCode.EXTRA_FIELD, CLEAN_EXTRACTION.meta)
CLEAN_CAPACITY = CapacityCalculated(Money(280_000), loans=Money(200_000), cap_basis_points=4000)
UNPARSED_OTHER_PAYMENTS = Finding(
    FieldName.TOTAL_OTHER_PAYMENTS, ReviewReason.UNPARSED_VALUE, "normalization"
)


class RuleReporting:
    def __init__(self, finding: Finding) -> None:
        self._finding = finding

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        return (self._finding,)


def analyze(
    extraction: RawExtraction | ExtractionRejected | None,
    read: DocumentText | ReadFailure = SOURCE,
    reference: ReferenceReceipt | ReferenceUnreadable | None = None,
    rules: Sequence[ValidationRule] | None = None,
) -> tuple[ReceiptAnalysis, AuditEntry]:
    audit = InMemoryAuditLog()
    use_case = AnalyzeReceipt(
        FakeReader(read),
        FakeExtractor(extraction),
        default_rules() if rules is None else rules,
        CAPACITY_POLICY,
        audit,
    )
    analysis = use_case.execute(CONTENT, reference)
    (entry,) = audit.entries
    return analysis, entry


def withheld_for(*fields: FieldName) -> CapacityWithheld:
    return CapacityWithheld((WithheldReason.REQUIRED_FIELD_IN_REVIEW,), fields)


def assert_nothing_was_accepted(analysis: ReceiptAnalysis, entry: AuditEntry) -> None:
    (finding,) = analysis.outcome.findings
    assert all(field.is_absent for field in analysis.receipt.header)
    assert analysis.receipt.lines == ()
    assert all(analysis.outcome.in_review(field) for field in FieldName)
    assert analysis.capacity == withheld_for(*(f for f in FieldName if f in REQUIRED_FIELDS))
    assert entry == AuditEntry(
        DOCUMENT_ID,
        ReviewStatus.NEEDS_REVIEW,
        review_reasons=(finding.reason,),
        fields_in_review=14,
        withheld_reasons=(WithheldReason.REQUIRED_FIELD_IN_REVIEW,),
    )


@pytest.mark.parametrize("code", ReadFailureCode)
def test_a_document_that_cannot_be_read_goes_to_review_without_calling_the_llm(
    code: ReadFailureCode,
) -> None:
    analysis, entry = analyze(extraction=None, read=ReadFailure(code))

    assert analysis.outcome.findings == (Finding(None, ReviewReason(code), "document_reading"),)
    assert analysis.extraction is None
    assert_nothing_was_accepted(analysis, entry)


def test_a_rejected_extraction_goes_to_review_and_keeps_its_cost() -> None:
    analysis, entry = analyze(REJECTED)

    assert analysis.outcome.findings == (
        Finding(None, ReviewReason.EXTRACTION_REJECTED, "extraction_contract"),
    )
    assert analysis.extraction == REJECTED
    assert_nothing_was_accepted(analysis, entry)


def test_an_unreadable_xml_sends_the_receipt_to_review_but_keeps_its_fields() -> None:
    analysis, _ = analyze(CLEAN_EXTRACTION, reference=ReferenceUnreadable())

    assert analysis.outcome.findings == (
        Finding(None, ReviewReason.REFERENCE_UNREADABLE, "reference_reading"),
    )
    assert analysis.receipt == CLEAN_RECEIPT
    assert analysis.capacity == CLEAN_CAPACITY


def test_an_unreadable_xml_is_reported_besides_an_unread_document() -> None:
    failure = ReadFailure(ReadFailureCode.NO_READABLE_TEXT)

    analysis, _ = analyze(extraction=None, read=failure, reference=ReferenceUnreadable())

    assert [finding.reason for finding in analysis.outcome.findings] == [
        ReviewReason.NO_READABLE_TEXT,
        ReviewReason.REFERENCE_UNREADABLE,
    ]


def test_a_net_pay_that_differs_from_the_xml_goes_to_review_and_is_not_overwritten() -> None:
    reference = replace(CLEAN_REFERENCE, net_pay=Money(960_000))

    analysis, _ = analyze(CLEAN_EXTRACTION, reference=reference)

    assert analysis.outcome.findings == (
        Finding(FieldName.NET_PAY, ReviewReason.REFERENCE_MISMATCH, "reference"),
    )
    assert analysis.receipt.net_pay.value == Money(1_000_000)
    assert analysis.capacity == withheld_for(FieldName.NET_PAY)


@pytest.mark.parametrize("reference", [None, CLEAN_REFERENCE], ids=["no XML", "same XML"])
def test_a_clean_receipt_is_accepted_with_its_capacity(reference: ReferenceReceipt | None) -> None:
    analysis, entry = analyze(CLEAN_EXTRACTION, reference=reference)

    assert analysis == ReceiptAnalysis(
        DOCUMENT_ID, CLEAN_EXTRACTION, CLEAN_RECEIPT, ReviewOutcome(()), CLEAN_CAPACITY
    )
    assert entry == AuditEntry(
        DOCUMENT_ID,
        ReviewStatus.ACCEPTED,
        review_reasons=(),
        fields_in_review=0,
        withheld_reasons=(),
    )


def test_an_omitted_loan_line_withholds_the_capacity() -> None:
    lines = tuple(line for line in CLEAN_EXTRACTION.lines if line.sat_code != "004")

    analysis, entry = analyze(replace(CLEAN_EXTRACTION, lines=lines))

    fields = (FieldName.TOTAL_DEDUCTIONS, FieldName.DEDUCTION_LINES)
    assert analysis.outcome.findings == tuple(
        Finding(field, ReviewReason.LINE_TOTALS_MISMATCH, "line_totals") for field in fields
    )
    assert analysis.capacity == withheld_for(*fields)
    # The audit lists each reason once.
    assert entry.review_reasons == (ReviewReason.LINE_TOTALS_MISMATCH,)
    assert entry.fields_in_review == 2


def test_a_missing_required_field_is_empty_and_in_review() -> None:
    analysis, _ = analyze(printing(FieldName.EMPLOYEE_CURP, None))

    assert analysis.receipt.employee_curp.value is None
    assert analysis.outcome.findings == (
        Finding(FieldName.EMPLOYEE_CURP, ReviewReason.MISSING_VALUE, "evidence"),
    )
    assert analysis.capacity == withheld_for(FieldName.EMPLOYEE_CURP)


def test_other_payments_that_do_not_parse_withhold_the_capacity() -> None:
    # The net pay arithmetic is skipped, so nothing has checked the net pay.
    analysis, _ = analyze(
        printing(FieldName.TOTAL_OTHER_PAYMENTS, "400,00"),
        read=DocumentText(SOURCE_TEXT + "400,00"),
    )

    assert analysis.outcome.findings == (UNPARSED_OTHER_PAYMENTS,)
    assert analysis.capacity == withheld_for(FieldName.TOTAL_OTHER_PAYMENTS)


def test_the_findings_of_the_normalization_and_of_every_given_rule_are_combined() -> None:
    given = tuple(
        Finding(FieldName.NET_PAY, ReviewReason.NET_PAY_MISMATCH, rule) for rule in ("one", "two")
    )

    analysis, _ = analyze(
        printing(FieldName.TOTAL_OTHER_PAYMENTS, "400,00"),
        rules=[RuleReporting(finding) for finding in given],
    )

    assert analysis.outcome.findings == (UNPARSED_OTHER_PAYMENTS, *given)
