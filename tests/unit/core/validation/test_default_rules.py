"""The default rules together: the outcome of a whole receipt."""

from dataclasses import replace

from app.core.identifiers import IdentifierProblem
from app.core.money import Money
from app.core.receipt import (
    ExtractedField,
    FieldName,
    LineKind,
    PayrollType,
    Receipt,
    ReferenceReceipt,
)
from app.core.review import Finding, ReviewOutcome, ReviewReason, ReviewStatus
from app.core.validation import default_rules
from tests.receipts import CLEAN_RECEIPT, CLEAN_REFERENCE, SOURCE_TEXT, findings_of


def review(
    receipt: Receipt, source: str = SOURCE_TEXT, reference: ReferenceReceipt | None = None
) -> ReviewOutcome:
    return ReviewOutcome(
        tuple(
            finding
            for rule in default_rules()
            for finding in findings_of(rule, receipt, source, reference)
        )
    )


def test_a_clean_ordinary_receipt_is_accepted() -> None:
    outcome = review(CLEAN_RECEIPT)

    assert outcome.findings == ()
    assert outcome.status is ReviewStatus.ACCEPTED


def test_an_extraordinary_receipt_goes_to_review_with_its_fields_accepted() -> None:
    printed = "NÓMINA EXTRAORDINARIA"
    payroll_type = ExtractedField(
        FieldName.PAYROLL_TYPE, "EXTRAORDINARIA", PayrollType.EXTRAORDINARY, printed
    )

    outcome = review(
        replace(CLEAN_RECEIPT, payroll_type=payroll_type),
        SOURCE_TEXT.replace("NÓMINA ORDINARIA", printed),
    )

    assert outcome.findings == (
        Finding(None, ReviewReason.EXTRAORDINARY_PAYROLL, "extraordinary_payroll"),
    )
    assert outcome.status is ReviewStatus.NEEDS_REVIEW
    assert not any(outcome.in_review(field) for field in FieldName)


def test_absent_deductions_count_as_zero_and_still_go_to_review_as_missing() -> None:
    printed = "NETO A PAGAR 12,900.00"
    receipt = replace(
        CLEAN_RECEIPT,
        total_deductions=ExtractedField(FieldName.TOTAL_DEDUCTIONS),
        net_pay=ExtractedField(FieldName.NET_PAY, "12,900.00", Money(1_290_000), printed),
        lines=tuple(line for line in CLEAN_RECEIPT.lines if line.kind is not LineKind.DEDUCTION),
    )

    outcome = review(receipt, SOURCE_TEXT + printed)

    # No arithmetic finding: 12,500.00 + 400.00 - 0 is the net pay.
    assert outcome.findings == (
        Finding(FieldName.TOTAL_DEDUCTIONS, ReviewReason.MISSING_VALUE, "evidence"),
        Finding(FieldName.DEDUCTION_LINES, ReviewReason.MISSING_VALUE, "evidence"),
    )


def test_every_rule_runs_and_reports_in_order() -> None:
    receipt = replace(
        CLEAN_RECEIPT,
        employer_name=ExtractedField(FieldName.EMPLOYER_NAME),
        employee_rfc=replace(CLEAN_RECEIPT.employee_rfc, value="ZUQX850230AB5"),
        employee_curp=replace(CLEAN_RECEIPT.employee_curp, value="ZUQX851330HDFRRL07"),
        period_end=replace(CLEAN_RECEIPT.period_end, value=None),
        payroll_type=replace(CLEAN_RECEIPT.payroll_type, value=PayrollType.EXTRAORDINARY),
        total_earnings=replace(CLEAN_RECEIPT.total_earnings, value=Money(1)),
    )

    outcome = review(receipt, reference=CLEAN_REFERENCE)
    reasons = {finding.rule: finding.reason for finding in outcome.findings}

    assert list(reasons.items()) == [
        ("evidence", ReviewReason.MISSING_VALUE),
        ("rfc", IdentifierProblem.RFC_CHECK_DIGIT),
        ("curp", IdentifierProblem.CURP_FORMAT),
        ("net_pay", ReviewReason.NET_PAY_MISMATCH),
        ("line_totals", ReviewReason.LINE_TOTALS_MISMATCH),
        ("period", ReviewReason.PERIOD_INCOHERENT),
        ("extraordinary_payroll", ReviewReason.EXTRAORDINARY_PAYROLL),
        ("reference", ReviewReason.REFERENCE_MISMATCH),
    ]
