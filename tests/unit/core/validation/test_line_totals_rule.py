"""Line totals rule: the lines of each list add up to its total, exact to the cent."""

from dataclasses import replace

import pytest

from app.core.money import Money
from app.core.receipt import ExtractedField, FieldName, LineKind
from app.core.review import Finding, ReviewReason
from app.core.validation.line_totals_rule import LineTotalsRule
from tests.receipts import CLEAN_RECEIPT, findings_of

EARNING, ISR, LOAN, OTHER_PAYMENT = CLEAN_RECEIPT.lines

TOTALS = [
    (LineKind.EARNING, FieldName.TOTAL_EARNINGS),
    (LineKind.DEDUCTION, FieldName.TOTAL_DEDUCTIONS),
    (LineKind.OTHER_PAYMENT, FieldName.TOTAL_OTHER_PAYMENTS),
]


def mismatch(kind: LineKind, total: FieldName) -> list[Finding]:
    reason = ReviewReason.LINE_TOTALS_MISMATCH
    return [Finding(total, reason, "line_totals"), Finding(kind.field, reason, "line_totals")]


def test_lines_that_add_up_to_their_totals_pass() -> None:
    assert findings_of(LineTotalsRule(), CLEAN_RECEIPT) == []


def test_an_omitted_loan_line_sends_the_deductions_to_review() -> None:
    receipt = replace(CLEAN_RECEIPT, lines=(EARNING, ISR, OTHER_PAYMENT))

    assert findings_of(LineTotalsRule(), receipt) == mismatch(
        LineKind.DEDUCTION, FieldName.TOTAL_DEDUCTIONS
    )


@pytest.mark.parametrize(("kind", "total"), TOTALS)
def test_one_cent_off_flags_only_that_total_and_its_lines(kind: LineKind, total: FieldName) -> None:
    extra_cent = replace(CLEAN_RECEIPT.lines_of(kind)[0], amount=Money(1))
    receipt = replace(CLEAN_RECEIPT, lines=(*CLEAN_RECEIPT.lines, extra_cent))

    assert findings_of(LineTotalsRule(), receipt) == mismatch(kind, total)


def test_an_absent_total_counts_as_zero() -> None:
    no_total = replace(
        CLEAN_RECEIPT, total_other_payments=ExtractedField(FieldName.TOTAL_OTHER_PAYMENTS)
    )
    nothing_printed = replace(no_total, lines=(EARNING, ISR, LOAN))

    assert findings_of(LineTotalsRule(), nothing_printed) == []
    assert findings_of(LineTotalsRule(), no_total) == mismatch(
        LineKind.OTHER_PAYMENT, FieldName.TOTAL_OTHER_PAYMENTS
    )


def test_an_amount_that_did_not_parse_leaves_nothing_to_compare() -> None:
    unparsed_total = replace(CLEAN_RECEIPT.total_deductions, value=None)
    unparsed_line = replace(LOAN, amount=None)

    for receipt in (
        replace(CLEAN_RECEIPT, total_deductions=unparsed_total),
        replace(CLEAN_RECEIPT, lines=(EARNING, ISR, unparsed_line, OTHER_PAYMENT)),
    ):
        assert findings_of(LineTotalsRule(), receipt) == []
