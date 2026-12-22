"""Net pay rule: earnings plus other payments minus deductions, exact to the cent."""

from dataclasses import replace

import pytest

from app.core.money import Money
from app.core.receipt import ExtractedField, FieldName, Receipt
from app.core.review import Finding, ReviewReason
from app.core.validation.net_pay_rule import NetPayRule
from tests.receipts import CLEAN_RECEIPT, findings_of

NO_EARNINGS = ExtractedField[Money](FieldName.TOTAL_EARNINGS)
NO_OTHER_PAYMENTS = ExtractedField[Money](FieldName.TOTAL_OTHER_PAYMENTS)
NO_DEDUCTIONS = ExtractedField[Money](FieldName.TOTAL_DEDUCTIONS)


def with_net_pay(cents: int, receipt: Receipt = CLEAN_RECEIPT) -> Receipt:
    return replace(receipt, net_pay=replace(receipt.net_pay, value=Money(cents)))


def every_amount(reason: ReviewReason) -> list[Finding]:
    return [
        Finding(FieldName.TOTAL_EARNINGS, reason, "net_pay"),
        Finding(FieldName.TOTAL_OTHER_PAYMENTS, reason, "net_pay"),
        Finding(FieldName.TOTAL_DEDUCTIONS, reason, "net_pay"),
        Finding(FieldName.NET_PAY, reason, "net_pay"),
    ]


@pytest.mark.parametrize(
    "receipt",
    [
        CLEAN_RECEIPT,
        with_net_pay(960_000, replace(CLEAN_RECEIPT, total_other_payments=NO_OTHER_PAYMENTS)),
        with_net_pay(1_290_000, replace(CLEAN_RECEIPT, total_deductions=NO_DEDUCTIONS)),
        with_net_pay(-250_000, replace(CLEAN_RECEIPT, total_earnings=NO_EARNINGS)),
    ],
    ids=["all totals", "no other payments", "no deductions", "no earnings"],
)
def test_totals_that_agree_pass_and_an_absent_one_counts_as_zero(receipt: Receipt) -> None:
    assert findings_of(NetPayRule(), receipt) == []


@pytest.mark.parametrize("cents", [999_999, 1_000_001])
def test_one_cent_off_sends_every_amount_to_review(cents: int) -> None:
    receipt = with_net_pay(cents)

    assert findings_of(NetPayRule(), receipt) == every_amount(ReviewReason.NET_PAY_MISMATCH)


def test_a_receipt_with_no_income_total_goes_to_review() -> None:
    receipt = replace(
        CLEAN_RECEIPT, total_earnings=NO_EARNINGS, total_other_payments=NO_OTHER_PAYMENTS
    )

    # The arithmetic agrees here, so only the missing income can be the reason.
    assert findings_of(NetPayRule(), with_net_pay(-290_000, receipt)) == every_amount(
        ReviewReason.NO_INCOME_TOTAL
    )


@pytest.mark.parametrize(
    "receipt",
    [
        replace(CLEAN_RECEIPT, total_earnings=replace(CLEAN_RECEIPT.total_earnings, value=None)),
        replace(CLEAN_RECEIPT, net_pay=replace(CLEAN_RECEIPT.net_pay, value=None)),
        replace(CLEAN_RECEIPT, net_pay=ExtractedField(FieldName.NET_PAY)),
    ],
    ids=["unparsed total", "unparsed net pay", "absent net pay"],
)
def test_an_amount_without_a_value_leaves_nothing_to_compare(receipt: Receipt) -> None:
    assert findings_of(NetPayRule(), receipt) == []
