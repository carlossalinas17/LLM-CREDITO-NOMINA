"""Evidence rule: a value counts only when the source text prints it."""

from collections.abc import Iterator, Sequence

from app.core.evidence import normalized_text, prints
from app.core.receipt import LineKind, Receipt
from app.core.review import Finding, ReviewReason
from app.core.validation.rule import RuleContext

_RULE = "evidence"


class EvidenceRule:
    """Checks that each value is present and backed by a fragment of the source text.

    Each field or line gets at most one finding: the first check it fails.
    """

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        source = normalized_text(ctx.document.text)
        return (*_header_findings(ctx.receipt, source), *_line_findings(ctx.receipt, source))


def _header_findings(receipt: Receipt, source: str) -> Iterator[Finding]:
    for field in receipt.header:
        if field.is_absent and field.name not in receipt.required_fields:
            continue
        reason = _problem((field.raw,), field.evidence, source)
        if reason is not None:
            yield Finding(field.name, reason, _RULE)


def _line_findings(receipt: Receipt, source: str) -> Iterator[Finding]:
    for kind in LineKind:
        lines = receipt.lines_of(kind)
        if kind.field in receipt.required_fields and not lines:
            yield Finding(kind.field, ReviewReason.MISSING_VALUE, _RULE)
        for position, line in enumerate(lines):
            reason = _problem(line.printed_values, line.evidence, source)
            if reason is not None:
                yield Finding(kind.field, reason, _RULE, line=position)


def _problem(
    printed_values: Sequence[str | None], evidence: str | None, source: str
) -> ReviewReason | None:
    values = [normalized_text(value or "") for value in printed_values]
    fragment = normalized_text(evidence or "")
    if not all(values):
        return ReviewReason.MISSING_VALUE
    if not fragment:
        return ReviewReason.MISSING_EVIDENCE
    if not prints(source, fragment):
        return ReviewReason.EVIDENCE_NOT_IN_SOURCE
    if not all(prints(fragment, value) for value in values):
        return ReviewReason.VALUE_NOT_IN_EVIDENCE
    return None
