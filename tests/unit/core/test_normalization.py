"""Normalization: printed strings become typed values, or a finding when they cannot."""

from dataclasses import replace
from datetime import date

import pytest

from app.core.money import Money
from app.core.normalization import normalize
from app.core.receipt import (
    ExtractionMeta,
    FieldName,
    LineKind,
    PayrollType,
    RawExtraction,
    RawField,
    RawLine,
)
from app.core.review import Finding, ReviewReason
from tests.receipts import CLEAN_RECEIPT

CLEAN_EXTRACTION = RawExtraction(
    header={field.name: RawField(field.raw, field.evidence) for field in CLEAN_RECEIPT.header},
    lines=tuple(
        RawLine(line.kind, line.sat_code, line.concept, line.printed_amount, line.evidence)
        for line in CLEAN_RECEIPT.lines
    ),
    meta=ExtractionMeta("model", "v1", input_tokens=900, output_tokens=300, latency_ms=1_200),
)


def printing(field: FieldName, printed: str | None) -> RawExtraction:
    header = {**CLEAN_EXTRACTION.header, field: RawField(printed, evidence=printed)}
    return replace(CLEAN_EXTRACTION, header=header)


def unparsed(field: FieldName, line: int | None = None) -> Finding:
    return Finding(field, ReviewReason.UNPARSED_VALUE, "normalization", line)


def test_a_clean_extraction_becomes_the_typed_receipt() -> None:
    assert normalize(CLEAN_EXTRACTION) == (CLEAN_RECEIPT, ())


@pytest.mark.parametrize(
    ("printed", "cents"),
    [
        ("10,000.00", 1_000_000),
        (" $10,000.00\n", 1_000_000),
        ("$ 10,000.00", 1_000_000),
        ("$\u00a010,000.00", 1_000_000),  # a no-break space
        ("$999,999,999,999.99", 99_999_999_999_999),
        ("99999999999999999.99", 9_999_999_999_999_999_999),  # 20 characters, the limit
    ],
)
def test_an_amount_is_read_as_printed(printed: str, cents: int) -> None:
    receipt, findings = normalize(printing(FieldName.NET_PAY, printed))

    assert receipt.net_pay.value == Money(cents)
    assert receipt.net_pay.raw == printed
    assert findings == ()


@pytest.mark.parametrize(
    "printed",
    [
        "10.000,00",
        "10.005",
        "-10.00",
        "$ 10 000.00",  # a space inside the number
        "$ $10.00",
        "$",
        "999999999999999999.99",  # 21 characters
        "9" * 5_000,  # int() raises from 4,301 digits
    ],
)
def test_an_amount_outside_the_grammar_goes_to_review(printed: str) -> None:
    receipt, findings = normalize(printing(FieldName.NET_PAY, printed))

    assert receipt.net_pay.value is None
    assert receipt.net_pay.raw == printed
    assert findings == (unparsed(FieldName.NET_PAY),)


@pytest.mark.parametrize("printed", ["2026-11-10", "10/11/2026", " 2026-11-10 "])
def test_a_date_is_read_with_the_day_before_the_month(printed: str) -> None:
    receipt, findings = normalize(printing(FieldName.PERIOD_START, printed))

    assert receipt.period_start.value == date(2026, 11, 10)
    assert findings == ()


@pytest.mark.parametrize(
    "printed",
    ["2026-02-30", "11/15/2026", "0000-01-01", "20261115", "10/11/26", "1/11/2026", "10-NOV-2026"],
)
def test_an_impossible_or_unknown_date_goes_to_review(printed: str) -> None:
    receipt, findings = normalize(printing(FieldName.PERIOD_END, printed))

    assert receipt.period_end.value is None
    assert findings == (unparsed(FieldName.PERIOD_END),)


@pytest.mark.parametrize(
    ("printed", "payroll_type"),
    [
        ("O", PayrollType.ORDINARY),
        ("Ordinaria", PayrollType.ORDINARY),
        ("O - Ordinaria", PayrollType.ORDINARY),
        ("NÓMINA ORDINARIA", PayrollType.ORDINARY),
        ("E", PayrollType.EXTRAORDINARY),
        ("Extraordinaria", PayrollType.EXTRAORDINARY),
        ("E - Extraordinaria", PayrollType.EXTRAORDINARY),
        ("Nómina extraordinaria", PayrollType.EXTRAORDINARY),
    ],
)
def test_the_payroll_type_is_read_whole(printed: str, payroll_type: PayrollType) -> None:
    receipt, findings = normalize(printing(FieldName.PAYROLL_TYPE, printed))

    assert receipt.payroll_type.value is payroll_type
    assert findings == ()


@pytest.mark.parametrize(
    "printed", ["EXTRA ORDINARIA", "NO ORDINARIA", "E - ORDINARIA", "QUINCENAL", "-"]
)
def test_any_other_payroll_type_goes_to_review(printed: str) -> None:
    receipt, findings = normalize(printing(FieldName.PAYROLL_TYPE, printed))

    assert receipt.payroll_type.value is None
    assert findings == (unparsed(FieldName.PAYROLL_TYPE),)


def test_text_keeps_its_characters_and_loses_only_extra_whitespace() -> None:
    receipt, findings = normalize(printing(FieldName.EMPLOYEE_NAME, " Xandrel\n  ZUVANDRÍ "))

    assert receipt.employee_name.value == "Xandrel ZUVANDRÍ"
    assert findings == ()


@pytest.mark.parametrize("printed", [None, "", "  "])
def test_a_value_that_was_not_printed_is_absent_and_not_unparsed(printed: str | None) -> None:
    receipt, findings = normalize(printing(FieldName.NET_PAY, printed))

    # The evidence rule reports what is missing and required.
    assert receipt.net_pay.is_absent
    assert findings == ()


def test_a_field_left_out_of_the_extraction_is_absent() -> None:
    receipt, findings = normalize(replace(CLEAN_EXTRACTION, header={}))

    assert all(field.is_absent for field in receipt.header)
    assert findings == ()


def test_the_empty_parts_of_a_line_are_missing() -> None:
    raw = RawLine(LineKind.DEDUCTION, sat_code="", concept=" ", amount="", evidence="")

    receipt, findings = normalize(replace(CLEAN_EXTRACTION, lines=(raw,)))

    (line,) = receipt.lines
    assert (line.sat_code, line.concept, line.amount) == (None, None, None)
    assert findings == ()


EARNING, TAX, LOAN, TRAVEL = CLEAN_EXTRACTION.lines


@pytest.mark.parametrize(
    "line",
    [
        replace(LOAN, amount="2.000,00"),
        replace(LOAN, sat_code="10"),
        replace(LOAN, sat_code="0100"),
        replace(LOAN, sat_code="O10"),
    ],
    ids=["amount", "short code", "long code", "letter in the code"],
)
def test_a_line_that_cannot_be_read_goes_to_review_by_its_position(line: RawLine) -> None:
    _, findings = normalize(replace(CLEAN_EXTRACTION, lines=(EARNING, TAX, line, TRAVEL)))

    # The second deduction, although it is the third line of the receipt.
    assert findings == (unparsed(FieldName.DEDUCTION_LINES, line=1),)
