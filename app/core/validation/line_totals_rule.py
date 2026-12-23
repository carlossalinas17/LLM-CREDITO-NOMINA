"""Line totals rule: each list of lines must add up to its printed total.

It catches a line the extraction left out, such as a loan that would otherwise be
missing from the discount capacity.
"""

from collections.abc import Iterator, Sequence

from app.core.receipt import LineKind, PayrollLine
from app.core.review import Finding, ReviewReason
from app.core.validation.amounts import cents_of
from app.core.validation.rule import RuleContext

_RULE = "line_totals"


class LineTotalsRule:
    """Compares each sum with its total, with no tolerance.

    A mismatch flags the total and the whole list: no single line is known to be wrong.
    """

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        return list(_findings(ctx))


def _findings(ctx: RuleContext) -> Iterator[Finding]:
    receipt = ctx.receipt
    for kind, total in (
        (LineKind.EARNING, receipt.total_earnings),
        (LineKind.DEDUCTION, receipt.total_deductions),
        (LineKind.OTHER_PAYMENT, receipt.total_other_payments),
    ):
        expected = cents_of(total)
        actual = _sum_of(receipt.lines_of(kind))
        if expected is None or actual is None or expected == actual:
            continue
        yield Finding(total.name, ReviewReason.LINE_TOTALS_MISMATCH, _RULE)
        yield Finding(kind.field, ReviewReason.LINE_TOTALS_MISMATCH, _RULE)


def _sum_of(lines: Sequence[PayrollLine]) -> int | None:
    """Add the lines up, or return None when one of them has no amount."""
    amounts = [line.amount.cents for line in lines if line.amount is not None]
    return sum(amounts) if len(amounts) == len(lines) else None
