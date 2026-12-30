"""Reference rule: when the XML of the receipt is supplied, every field must agree with it."""

from collections import Counter
from collections.abc import Iterator, Sequence

from app.core.money import Money
from app.core.receipt import ExtractedField, LineKind, PayrollLine, Receipt, ReferenceReceipt
from app.core.review import Finding, ReviewReason
from app.core.validation.amounts import cents_of
from app.core.validation.rule import RuleContext
from app.core.words import folded_words

_RULE = "reference"


class ReferenceRule:
    """Compares each field and line with the XML. It reports a difference and corrects nothing.

    Names and concepts are compared word by word, without case, accents or punctuation: the
    loan classification reads them the same way. Everything else must be equal.
    """

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        if ctx.reference is None:
            return ()
        return (
            *_header_findings(ctx.receipt, ctx.reference),
            *_line_findings(ctx.receipt, ctx.reference),
        )


def _header_findings(receipt: Receipt, reference: ReferenceReceipt) -> Iterator[Finding]:
    comparisons: tuple[tuple[ExtractedField[object], bool], ...] = (
        (receipt.employee_name, _same_words(receipt.employee_name, reference.employee_name)),
        (receipt.employee_rfc, receipt.employee_rfc.value == reference.employee_rfc),
        (receipt.employee_curp, receipt.employee_curp.value == reference.employee_curp),
        (receipt.employer_name, _same_words(receipt.employer_name, reference.employer_name)),
        (receipt.period_start, receipt.period_start.value == reference.period_start),
        (receipt.period_end, receipt.period_end.value == reference.period_end),
        (receipt.payroll_type, receipt.payroll_type.value == reference.payroll_type),
        (receipt.total_earnings, _same_total(receipt.total_earnings, reference.total_earnings)),
        (
            receipt.total_deductions,
            _same_total(receipt.total_deductions, reference.total_deductions),
        ),
        (receipt.net_pay, receipt.net_pay.value == reference.net_pay),
        (
            receipt.total_other_payments,
            _same_total(receipt.total_other_payments, reference.total_other_payments),
        ),
    )
    for field, agrees in comparisons:
        if not agrees:
            yield Finding(field.name, ReviewReason.REFERENCE_MISMATCH, _RULE)


def _line_findings(receipt: Receipt, reference: ReferenceReceipt) -> Iterator[Finding]:
    """Pair equal lines, in any order. A line the receipt lacks has no position to name."""
    for kind in LineKind:
        lines = receipt.lines_of(kind)
        expected = [_values(line) for line in reference.lines if line.kind is kind]
        unpaired = Counter(expected)
        for position, line in enumerate(lines):
            values = _values(line)
            if unpaired[values] > 0:
                unpaired[values] -= 1
            else:
                yield Finding(kind.field, ReviewReason.REFERENCE_MISMATCH, _RULE, line=position)
        if len(expected) > len(lines):
            yield Finding(kind.field, ReviewReason.REFERENCE_MISMATCH, _RULE)


def _values(line: PayrollLine) -> tuple[str | None, tuple[str, ...], Money | None]:
    return line.sat_code, tuple(folded_words(line.concept or "")), line.amount


def _same_words(field: ExtractedField[str], expected: str) -> bool:
    return folded_words(field.value or "") == folded_words(expected)


def _same_total(total: ExtractedField[Money], expected: Money | None) -> bool:
    """A total that the XML omits is zero, like one that the receipt does not print."""
    return cents_of(total) == (0 if expected is None else expected.cents)
