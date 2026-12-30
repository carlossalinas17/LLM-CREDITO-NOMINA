"""Discount capacity: how much more can be discounted from one pay period.

The result covers the pay period of the receipt and is never converted to a month.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.core.money import Money
from app.core.receipt import FieldName, LineKind, PayrollLine, PayrollType, Receipt
from app.core.review import ReviewOutcome
from app.core.words import folded_words


@dataclass(frozen=True, slots=True)
class CapacityPolicy:
    """The numbers and lists of the credit policy."""

    cap_basis_points: int
    loan_codes: frozenset[str]
    keyword_code: str  # a loan only when its concept holds a keyword
    keyword_prefixes: tuple[str, ...]  # uppercase, without accents
    keywords: frozenset[str]  # whole words, uppercase, without accents


class WithheldReason(StrEnum):
    REQUIRED_FIELD_IN_REVIEW = "required_field_in_review"
    EXTRAORDINARY_PAYROLL = "extraordinary_payroll"


@dataclass(frozen=True, slots=True)
class CapacityCalculated:
    """An amount of zero is a result: nothing more can be discounted."""

    amount: Money
    loans: Money
    cap_basis_points: int


@dataclass(frozen=True, slots=True)
class CapacityWithheld:
    """No capacity was calculated. It has no amount, so nobody can read it as zero."""

    reasons: tuple[WithheldReason, ...]
    fields: tuple[FieldName, ...]  # the required fields in review


def discount_capacity(
    receipt: Receipt, outcome: ReviewOutcome, policy: CapacityPolicy
) -> CapacityCalculated | CapacityWithheld:
    """Compute max(0, cap x (net pay + loans) - loans), or say why it is withheld."""
    fields = tuple(
        field
        for field in FieldName
        if field in receipt.required_fields and outcome.in_review(field)
    )
    reasons: list[WithheldReason] = []
    if fields:
        reasons.append(WithheldReason.REQUIRED_FIELD_IN_REVIEW)
    if receipt.payroll_type.value is PayrollType.EXTRAORDINARY:
        reasons.append(WithheldReason.EXTRAORDINARY_PAYROLL)
    if reasons:
        return CapacityWithheld(tuple(reasons), fields)

    net_pay = receipt.net_pay.value
    loans = existing_loans(receipt, policy)
    if net_pay is None or loans is None:
        raise ValueError("an accepted amount has no value")
    discountable = Money(net_pay.cents + loans.cents).times_basis_points(policy.cap_basis_points)
    amount = Money(max(0, discountable.cents - loans.cents))
    return CapacityCalculated(amount, loans, policy.cap_basis_points)


def existing_loans(receipt: Receipt, policy: CapacityPolicy) -> Money | None:
    """Add up the deduction lines that repay a loan, or None when one has no amount."""
    cents = 0
    for line in receipt.lines_of(LineKind.DEDUCTION):
        if not _is_loan(line, policy):
            continue
        if line.amount is None:
            return None
        cents += line.amount.cents
    return Money(cents)


def _is_loan(line: PayrollLine, policy: CapacityPolicy) -> bool:
    if line.sat_code in policy.loan_codes:
        return True
    return line.sat_code == policy.keyword_code and any(
        word in policy.keywords or word.startswith(policy.keyword_prefixes)
        for word in folded_words(line.concept or "")
    )
