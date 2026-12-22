"""Period rule: the pay period runs between two real dates, in order."""

from collections.abc import Sequence

from app.core.review import Finding, ReviewReason
from app.core.validation.rule import RuleContext

_RULE = "period"


class PeriodRule:
    """Checks that both dates exist and that the start is on or before the end.

    An impossible date such as February 30 has no value. The length is not limited.
    """

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        start, end = ctx.receipt.period_start, ctx.receipt.period_end
        if start.value is not None and end.value is not None and start.value <= end.value:
            return ()
        return [Finding(date.name, ReviewReason.PERIOD_INCOHERENT, _RULE) for date in (start, end)]
