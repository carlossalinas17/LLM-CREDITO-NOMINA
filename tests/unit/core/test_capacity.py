"""Discount capacity: which deductions are loans, the formula and when it is withheld."""

from dataclasses import replace

import pytest

from app.core.capacity import (
    CapacityCalculated,
    CapacityWithheld,
    WithheldReason,
    discount_capacity,
    existing_loans,
)
from app.core.identifiers import IdentifierProblem
from app.core.money import Money
from app.core.receipt import (
    ExtractedField,
    FieldName,
    LineKind,
    PayrollLine,
    PayrollType,
    Receipt,
)
from app.core.review import Finding, ReviewOutcome, ReviewReason
from app.settings import CAPACITY_POLICY
from tests.receipts import CLEAN_RECEIPT

ACCEPTED = ReviewOutcome(findings=())
EXTRAORDINARY = replace(
    CLEAN_RECEIPT,
    payroll_type=replace(CLEAN_RECEIPT.payroll_type, value=PayrollType.EXTRAORDINARY),
)


def deduction(sat_code: str, cents: int, concept: str = "CONCEPTO") -> PayrollLine:
    return PayrollLine(LineKind.DEDUCTION, concept, Money(cents), sat_code)


def with_lines(*lines: PayrollLine) -> Receipt:
    return replace(CLEAN_RECEIPT, lines=lines)


def test_only_the_loan_codes_add_up() -> None:
    receipt = with_lines(
        deduction("009", 1),
        deduction("010", 150_000),
        deduction("011", 50_000),
        deduction("002", 90_000, concept="PRÉSTAMO"),
        PayrollLine(LineKind.EARNING, "PRÉSTAMO", Money(70_000), sat_code="010"),
    )

    assert existing_loans(receipt, CAPACITY_POLICY) == Money(200_001)


@pytest.mark.parametrize(
    "concept",
    [
        "PRESTAMO",
        "Préstamo personal",
        "pre\u0301stamo",  # the accent as a separate character
        "DESC.CRÉDITOS",
        "FINANCIAMIENTO",
        "AMORTIZACIÓN",
        "ADEUDO ANTERIOR",
        "MUTUO",
        "PTMO. 3/12",
        "CRED",
        "ABONO A PRÉSTAMO",
    ],
)
def test_code_004_is_a_loan_when_its_concept_holds_a_keyword(concept: str) -> None:
    receipt = with_lines(deduction("004", 30_000, concept))

    assert existing_loans(receipt, CAPACITY_POLICY) == Money(30_000)


@pytest.mark.parametrize(
    "concept",
    [
        "ABONO",
        "AHORRO",
        "CUOTA",
        "SEGURO",
        "PRESTACIONES",
        "CREDENCIAL",
        "ACREDITACIÓN",  # a keyword inside a word
        "PTMOX",
    ],
)
def test_code_004_without_a_keyword_is_not_a_loan(concept: str) -> None:
    receipt = with_lines(deduction("004", 30_000, concept))

    assert existing_loans(receipt, CAPACITY_POLICY) == Money(0)


def with_amounts(net_pay: int, loans: int) -> Receipt:
    return replace(
        with_lines(deduction("010", loans)),
        net_pay=replace(CLEAN_RECEIPT.net_pay, value=Money(net_pay)),
    )


def in_review(*fields: FieldName) -> ReviewOutcome:
    return ReviewOutcome(
        tuple(Finding(field, ReviewReason.MISSING_EVIDENCE, "evidence") for field in fields)
    )


@pytest.mark.parametrize(
    ("net_pay", "loans", "capacity"),
    [
        (1_000_000, 200_000, 280_000),
        (500_000, 400_000, 0),  # not -40,000, and not withheld either
        (3_001, 1_001, 600),  # rounding each part separately would give 599
    ],
    ids=["reference example", "zero floor", "rounded once"],
)
def test_capacity_is_the_cap_minus_the_existing_loans(
    net_pay: int, loans: int, capacity: int
) -> None:
    result = discount_capacity(with_amounts(net_pay, loans), ACCEPTED, CAPACITY_POLICY)

    assert result == CapacityCalculated(Money(capacity), loans=Money(loans), cap_basis_points=4000)


def test_an_exact_half_cent_rounds_away_from_zero() -> None:
    policy = replace(CAPACITY_POLICY, cap_basis_points=2500)

    result = discount_capacity(with_amounts(1_002, 0), ACCEPTED, policy)

    assert result == CapacityCalculated(Money(251), loans=Money(0), cap_basis_points=2500)


def test_a_required_field_in_review_withholds_the_capacity_and_is_named() -> None:
    outcome = ReviewOutcome(
        (Finding(FieldName.EMPLOYEE_RFC, IdentifierProblem.RFC_CHECK_DIGIT, "rfc"),)
    )

    assert discount_capacity(CLEAN_RECEIPT, outcome, CAPACITY_POLICY) == CapacityWithheld(
        reasons=(WithheldReason.REQUIRED_FIELD_IN_REVIEW,), fields=(FieldName.EMPLOYEE_RFC,)
    )


def test_an_extraordinary_receipt_withholds_the_capacity() -> None:
    outcome = ReviewOutcome(
        (Finding(None, ReviewReason.EXTRAORDINARY_PAYROLL, "extraordinary_payroll"),)
    )

    assert discount_capacity(EXTRAORDINARY, outcome, CAPACITY_POLICY) == CapacityWithheld(
        reasons=(WithheldReason.EXTRAORDINARY_PAYROLL,), fields=()
    )


def test_every_reason_and_field_is_reported() -> None:
    outcome = in_review(FieldName.NET_PAY, FieldName.EMPLOYEE_NAME)

    assert discount_capacity(EXTRAORDINARY, outcome, CAPACITY_POLICY) == CapacityWithheld(
        reasons=(WithheldReason.REQUIRED_FIELD_IN_REVIEW, WithheldReason.EXTRAORDINARY_PAYROLL),
        fields=(FieldName.EMPLOYEE_NAME, FieldName.NET_PAY),
    )


def test_other_payment_lines_are_required_only_when_their_total_is_printed() -> None:
    outcome = in_review(FieldName.OTHER_PAYMENT_LINES)
    without_total = replace(
        CLEAN_RECEIPT, total_other_payments=ExtractedField(FieldName.TOTAL_OTHER_PAYMENTS)
    )

    assert discount_capacity(CLEAN_RECEIPT, outcome, CAPACITY_POLICY) == CapacityWithheld(
        reasons=(WithheldReason.REQUIRED_FIELD_IN_REVIEW,), fields=(FieldName.OTHER_PAYMENT_LINES,)
    )
    assert isinstance(
        discount_capacity(without_total, outcome, CAPACITY_POLICY), CapacityCalculated
    )


@pytest.mark.parametrize(
    "receipt",
    [
        replace(CLEAN_RECEIPT, net_pay=replace(CLEAN_RECEIPT.net_pay, value=None)),
        with_lines(PayrollLine(LineKind.DEDUCTION, "PRÉSTAMO", amount=None, sat_code="010")),
    ],
    ids=["net pay", "loan line"],
)
def test_an_accepted_amount_without_a_value_is_an_error_not_a_zero(receipt: Receipt) -> None:
    with pytest.raises(ValueError, match="accepted amount has no value"):
        discount_capacity(receipt, ACCEPTED, CAPACITY_POLICY)
