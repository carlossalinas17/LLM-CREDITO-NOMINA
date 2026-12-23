"""Net pay rule: the printed totals must add up to the printed net pay."""

from collections.abc import Sequence

from app.core.receipt import Receipt
from app.core.review import Finding, ReviewReason
from app.core.validation.amounts import cents_of
from app.core.validation.rule import RuleContext

_RULE = "net_pay"


class NetPayRule:
    """Checks earnings + other payments - deductions = net pay, with no tolerance.

    A failure flags the four amounts, absent ones included: any of them can be the wrong one.
    """

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        receipt = ctx.receipt
        reason = _problem(receipt)
        if reason is None:
            return ()
        amounts = (
            receipt.total_earnings,
            receipt.total_other_payments,
            receipt.total_deductions,
            receipt.net_pay,
        )
        return [Finding(amount.name, reason, _RULE) for amount in amounts]


def _problem(receipt: Receipt) -> ReviewReason | None:
    if receipt.total_earnings.is_absent and receipt.total_other_payments.is_absent:
        return ReviewReason.NO_INCOME_TOTAL
    earnings = cents_of(receipt.total_earnings)
    other_payments = cents_of(receipt.total_other_payments)
    deductions = cents_of(receipt.total_deductions)
    net_pay = receipt.net_pay.value
    if earnings is None or other_payments is None or deductions is None or net_pay is None:
        return None
    if earnings + other_payments - deductions != net_pay.cents:
        return ReviewReason.NET_PAY_MISMATCH
    return None
