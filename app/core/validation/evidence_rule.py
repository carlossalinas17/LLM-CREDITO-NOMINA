"""Evidence rule: a value counts only when the source text prints it."""

import re
import unicodedata
from collections.abc import Iterator, Sequence

from app.core.receipt import REQUIRED_FIELDS, LineKind, Receipt
from app.core.review import Finding, ReviewReason
from app.core.validation.rule import RuleContext

_RULE = "evidence"

# Digit groups joined by a comma or a point are one number, whatever the script.
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


class EvidenceRule:
    """Checks that each value is present and backed by a fragment of the source text.

    Each field or line gets at most one finding: the first check it fails.
    """

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        source = _normalize(ctx.document.text)
        return (*_header_findings(ctx.receipt, source), *_line_findings(ctx.receipt, source))


def _header_findings(receipt: Receipt, source: str) -> Iterator[Finding]:
    for field in receipt.header:
        if field.is_absent and field.name not in REQUIRED_FIELDS:
            continue
        reason = _problem((field.raw,), field.evidence, source)
        if reason is not None:
            yield Finding(field.name, reason, _RULE)


def _line_findings(receipt: Receipt, source: str) -> Iterator[Finding]:
    for kind in LineKind:
        lines = receipt.lines_of(kind)
        # Other payment lines become required when their total is printed.
        required = kind.field in REQUIRED_FIELDS or not receipt.total_other_payments.is_absent
        if required and not lines:
            yield Finding(kind.field, ReviewReason.MISSING_VALUE, _RULE)
        for position, line in enumerate(lines):
            reason = _problem(line.printed_values, line.evidence, source)
            if reason is not None:
                yield Finding(kind.field, reason, _RULE, line=position)


def _problem(
    printed_values: Sequence[str | None], evidence: str | None, source: str
) -> ReviewReason | None:
    values = [_normalize(value or "") for value in printed_values]
    fragment = _normalize(evidence or "")
    if not all(values):
        return ReviewReason.MISSING_VALUE
    if not fragment:
        return ReviewReason.MISSING_EVIDENCE
    if not _prints(source, fragment):
        return ReviewReason.EVIDENCE_NOT_IN_SOURCE
    if not all(_prints(fragment, value) for value in values):
        return ReviewReason.VALUE_NOT_IN_EVIDENCE
    return None


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _prints(text: str, fragment: str) -> bool:
    """Tell whether the text holds the fragment without cutting a number short.

    A plain substring test would find 1,000.00 inside a printed 11,000.00.
    """
    inside_a_number = {
        position
        for number in _NUMBER.finditer(text)
        for position in range(number.start() + 1, number.end())
    }
    start = text.find(fragment)
    while start >= 0:
        if inside_a_number.isdisjoint((start, start + len(fragment))):
            return True
        start = text.find(fragment, start + 1)
    return False
