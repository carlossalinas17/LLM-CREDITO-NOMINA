"""Evidence rule: every value is backed by a fragment that the source text really prints."""

import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from app.core.document import DocumentText
from app.core.money import Money
from app.core.receipt import (
    REQUIRED_FIELDS,
    ExtractedField,
    FieldName,
    LineKind,
    PayrollLine,
    Receipt,
)
from app.core.review import Finding, ReviewReason
from app.core.validation.evidence_rule import EvidenceRule
from app.core.validation.rule import RuleContext, ValidationRule
from tests.receipts import CLEAN_RECEIPT, SOURCE_TEXT

LINE_FIELDS = {kind.field for kind in LineKind}


def check(receipt: Receipt, source: str = SOURCE_TEXT) -> Sequence[Finding]:
    rule: ValidationRule = EvidenceRule()
    return list(rule.check(RuleContext(receipt, DocumentText(source))))


def with_net_pay(raw: str, evidence: str | None) -> Receipt:
    return replace(
        CLEAN_RECEIPT, net_pay=ExtractedField[Money](FieldName.NET_PAY, raw, None, evidence)
    )


def net_pay_finding(reason: ReviewReason) -> list[Finding]:
    return [Finding(FieldName.NET_PAY, reason, "evidence")]


def without_lines(kind: LineKind) -> Receipt:
    return replace(
        CLEAN_RECEIPT, lines=tuple(line for line in CLEAN_RECEIPT.lines if line.kind is not kind)
    )


def test_values_backed_by_the_source_text_pass() -> None:
    assert check(CLEAN_RECEIPT) == []


@pytest.mark.parametrize(
    ("raw", "evidence", "reason"),
    [
        ("10,000.00", None, ReviewReason.MISSING_EVIDENCE),
        ("10,000.00", " \n", ReviewReason.MISSING_EVIDENCE),
        ("10,000.00", "IMPORTE NETO 10,000.00", ReviewReason.EVIDENCE_NOT_IN_SOURCE),
        ("10,000.00", "neto a pagar 10,000.00", ReviewReason.EVIDENCE_NOT_IN_SOURCE),
        ("10,000.00", "NETO A PAGAR", ReviewReason.VALUE_NOT_IN_EVIDENCE),
        ("10000.00", "NETO A PAGAR 10,000.00", ReviewReason.VALUE_NOT_IN_EVIDENCE),
    ],
)
def test_a_value_without_support_goes_to_review(
    raw: str, evidence: str | None, reason: ReviewReason
) -> None:
    assert check(with_net_pay(raw, evidence)) == net_pay_finding(reason)


CUT_NUMBERS = [
    ("1,000.00", "11,000.00"),
    ("345.00", "12,345.00"),
    (",345.00", "12,345.00"),
    ("7,000", "7,000.00"),
    ("7,000.0", "7,000.00"),
    ("7", "7,000.00"),
    ("1,000.00", "\u06611,000.00"),  # digit of another script
]


@pytest.mark.parametrize(("cut", "printed"), CUT_NUMBERS)
def test_a_value_cut_from_a_longer_number_goes_to_review(cut: str, printed: str) -> None:
    receipt = with_net_pay(cut, f"AJUSTE {printed}")

    findings = check(receipt, f"{SOURCE_TEXT}AJUSTE {printed}")

    assert findings == net_pay_finding(ReviewReason.VALUE_NOT_IN_EVIDENCE)


@pytest.mark.parametrize(("cut", "printed"), CUT_NUMBERS)
def test_a_fragment_cut_from_a_longer_number_goes_to_review(cut: str, printed: str) -> None:
    findings = check(with_net_pay(cut, cut), f"{SOURCE_TEXT}AJUSTE {printed}")

    assert findings == net_pay_finding(ReviewReason.EVIDENCE_NOT_IN_SOURCE)


@pytest.mark.parametrize(
    "evidence",
    [
        "SALDO 11,000.00 NETO 1,000.00",  # the first match is cut, the second is not
        "NETO:$1,000.00.",
        "NETO (1,000.00), PAGADO",
    ],
)
def test_a_whole_number_passes_next_to_other_text(evidence: str) -> None:
    assert check(with_net_pay("1,000.00", evidence), SOURCE_TEXT + evidence) == []


def test_whitespace_differences_are_ignored() -> None:
    receipt = with_net_pay(" 10,000.00 ", "NETO  A\nPAGAR\t10,000.00")

    assert check(receipt) == []
    assert check(CLEAN_RECEIPT, SOURCE_TEXT.replace(" ", "\n  ")) == []


def test_composed_and_decomposed_accents_are_equal() -> None:
    decomposed = unicodedata.normalize("NFD", "MANUFACTURAS ZYLTHERÁ")
    employer = ExtractedField[str](FieldName.EMPLOYER_NAME, decomposed, None, decomposed)

    assert check(replace(CLEAN_RECEIPT, employer_name=employer)) == []
    assert check(CLEAN_RECEIPT, unicodedata.normalize("NFD", SOURCE_TEXT)) == []


@pytest.mark.parametrize("field", sorted(REQUIRED_FIELDS - LINE_FIELDS))
def test_a_missing_required_value_goes_to_review(field: FieldName) -> None:
    absent: dict[str, Any] = {field.value: ExtractedField(field)}

    assert check(replace(CLEAN_RECEIPT, **absent)) == [
        Finding(field, ReviewReason.MISSING_VALUE, "evidence")
    ]


@pytest.mark.parametrize("kind", LineKind)
def test_missing_lines_go_to_review(kind: LineKind) -> None:
    # Other payment lines are required here because their total is printed.
    assert check(without_lines(kind)) == [
        Finding(kind.field, ReviewReason.MISSING_VALUE, "evidence")
    ]


def test_absent_other_payments_do_not_go_to_review() -> None:
    receipt = replace(
        without_lines(LineKind.OTHER_PAYMENT),
        total_other_payments=ExtractedField(FieldName.TOTAL_OTHER_PAYMENTS),
    )

    assert check(receipt) == []


ISR = CLEAN_RECEIPT.lines[1]


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        (replace(ISR, sat_code=None), ReviewReason.MISSING_VALUE),
        (replace(ISR, concept=" "), ReviewReason.MISSING_VALUE),
        (replace(ISR, printed_amount=None), ReviewReason.MISSING_VALUE),
        (replace(ISR, evidence=None), ReviewReason.MISSING_EVIDENCE),
        (replace(ISR, evidence="002 ISR 901.00"), ReviewReason.EVIDENCE_NOT_IN_SOURCE),
        (replace(ISR, sat_code="02"), ReviewReason.VALUE_NOT_IN_EVIDENCE),
        (replace(ISR, concept="IMSS"), ReviewReason.VALUE_NOT_IN_EVIDENCE),
    ],
)
def test_a_line_finding_names_the_position_of_the_line(
    line: PayrollLine, reason: ReviewReason
) -> None:
    earning, _, loan, other_payment = CLEAN_RECEIPT.lines
    receipt = replace(CLEAN_RECEIPT, lines=(earning, loan, line, other_payment))

    assert check(receipt) == [Finding(FieldName.DEDUCTION_LINES, reason, "evidence", line=1)]
