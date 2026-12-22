"""Extraordinary payroll rule: such a receipt says nothing about regular income."""

from collections.abc import Sequence

from app.core.receipt import PayrollType
from app.core.review import Finding, ReviewReason
from app.core.validation.rule import RuleContext

_RULE = "extraordinary_payroll"


class ExtraordinaryPayrollRule:
    """Sends the receipt to review as a whole. Its fields stay accepted."""

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        if ctx.receipt.payroll_type.value is not PayrollType.EXTRAORDINARY:
            return ()
        return (Finding(None, ReviewReason.EXTRAORDINARY_PAYROLL, _RULE),)
