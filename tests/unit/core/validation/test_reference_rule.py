"""Reference rule: every extracted field against the XML, when there is one."""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from app.core.money import Money
from app.core.receipt import ExtractedField, FieldName, LineKind, PayrollLine, PayrollType, Receipt
from app.core.review import Finding, ReviewReason
from app.core.validation.reference_rule import ReferenceRule
from tests.receipts import CLEAN_RECEIPT, CLEAN_REFERENCE, findings_of

SALARY, TAX, LOAN, TRAVEL = CLEAN_REFERENCE.lines
NO_OTHER_PAYMENTS = ExtractedField[Money](FieldName.TOTAL_OTHER_PAYMENTS)


def mismatch(field: FieldName, line: int | None = None) -> Finding:
    return Finding(field, ReviewReason.REFERENCE_MISMATCH, "reference", line)


def with_reference_lines(*lines: PayrollLine) -> list[Finding]:
    reference = replace(CLEAN_REFERENCE, lines=lines)
    return findings_of(ReferenceRule(), CLEAN_RECEIPT, reference=reference)


def test_without_an_xml_nothing_is_compared() -> None:
    assert findings_of(ReferenceRule(), CLEAN_RECEIPT, reference=None) == []


def test_a_receipt_equal_to_its_xml_passes() -> None:
    assert findings_of(ReferenceRule(), CLEAN_RECEIPT, reference=CLEAN_REFERENCE) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        (FieldName.EMPLOYEE_NAME, "XANDREL ZUVANDRI"),
        (FieldName.EMPLOYEE_RFC, "ZUQX850230AB5"),
        (FieldName.EMPLOYEE_CURP, "ZUQX850230HDFRRL08"),
        (FieldName.EMPLOYER_NAME, "TEXTILES OXVARENA"),
        (FieldName.PERIOD_START, date(2026, 11, 2)),
        (FieldName.PERIOD_END, date(2026, 11, 14)),
        (FieldName.PAYROLL_TYPE, PayrollType.EXTRAORDINARY),
        (FieldName.TOTAL_EARNINGS, Money(1_250_001)),
        (FieldName.TOTAL_DEDUCTIONS, None),
        (FieldName.NET_PAY, Money(960_000)),
        (FieldName.TOTAL_OTHER_PAYMENTS, Money(39_999)),
    ],
)
def test_a_field_that_differs_from_the_xml_goes_to_review(field: FieldName, value: Any) -> None:
    reference = replace(CLEAN_REFERENCE, **{field.value: value})

    assert findings_of(ReferenceRule(), CLEAN_RECEIPT, reference=reference) == [mismatch(field)]


@pytest.mark.parametrize(
    "receipt",
    [
        replace(CLEAN_RECEIPT, net_pay=ExtractedField(FieldName.NET_PAY)),
        replace(CLEAN_RECEIPT, net_pay=ExtractedField(FieldName.NET_PAY, "10.000,00")),
    ],
    ids=["absent", "unparsed"],
)
def test_a_field_without_a_value_does_not_match_the_xml(receipt: Receipt) -> None:
    # Not even a net pay of zero, which only an optional total may leave out.
    reference = replace(CLEAN_REFERENCE, net_pay=Money(0))

    assert findings_of(ReferenceRule(), receipt, reference=reference) == [
        mismatch(FieldName.NET_PAY)
    ]


@pytest.mark.parametrize(
    "printed",
    [
        NO_OTHER_PAYMENTS,
        replace(NO_OTHER_PAYMENTS, raw="0.00", value=Money(0)),
    ],
    ids=["absent", "zero"],
)
def test_a_total_that_the_xml_omits_is_zero(printed: ExtractedField[Money]) -> None:
    receipt = replace(CLEAN_RECEIPT, total_other_payments=printed, lines=CLEAN_RECEIPT.lines[:3])
    reference = replace(CLEAN_REFERENCE, total_other_payments=None, lines=(SALARY, TAX, LOAN))

    assert findings_of(ReferenceRule(), receipt, reference=reference) == []


def test_a_total_that_does_not_parse_is_not_the_zero_of_the_xml() -> None:
    receipt = replace(CLEAN_RECEIPT, total_other_payments=replace(NO_OTHER_PAYMENTS, raw="400,00"))
    reference = replace(CLEAN_REFERENCE, total_other_payments=None)

    assert findings_of(ReferenceRule(), receipt, reference=reference) == [
        mismatch(FieldName.TOTAL_OTHER_PAYMENTS)
    ]


def test_case_accents_and_punctuation_are_not_a_difference() -> None:
    reference = replace(
        CLEAN_REFERENCE,
        employee_name="Xandrel  Zuvandri Queltar",
        employer_name="Manufacturas Zylthera",
        lines=(SALARY, TAX, replace(LOAN, concept="Prestamo."), TRAVEL),
    )

    assert findings_of(ReferenceRule(), CLEAN_RECEIPT, reference=reference) == []


def test_the_order_of_the_lines_is_not_a_difference() -> None:
    assert with_reference_lines(TRAVEL, LOAN, TAX, SALARY) == []


@pytest.mark.parametrize(
    "changed",
    [
        replace(LOAN, concept="ANTICIPO"),
        replace(LOAN, amount=Money(200_001)),
        replace(LOAN, sat_code="010"),
    ],
    ids=["concept", "amount", "SAT code"],
)
def test_a_line_that_differs_from_the_xml_is_named_by_its_position(changed: PayrollLine) -> None:
    assert with_reference_lines(SALARY, TAX, changed, TRAVEL) == [
        mismatch(FieldName.DEDUCTION_LINES, line=1)
    ]


def test_a_line_that_the_extraction_left_out_is_reported_on_its_list() -> None:
    # A repeated line counts twice, so the second one is missing from the receipt.
    assert with_reference_lines(SALARY, TAX, LOAN, LOAN, TRAVEL) == [
        mismatch(LineKind.DEDUCTION.field)
    ]


def test_a_line_that_the_xml_does_not_have_goes_to_review() -> None:
    assert with_reference_lines(SALARY, LOAN, TRAVEL) == [
        mismatch(FieldName.DEDUCTION_LINES, line=0)
    ]


def test_a_line_that_the_extraction_repeated_goes_to_review() -> None:
    loan = CLEAN_RECEIPT.lines[2]
    receipt = replace(CLEAN_RECEIPT, lines=(*CLEAN_RECEIPT.lines, loan))

    assert findings_of(ReferenceRule(), receipt, reference=CLEAN_REFERENCE) == [
        mismatch(FieldName.DEDUCTION_LINES, line=2)
    ]
