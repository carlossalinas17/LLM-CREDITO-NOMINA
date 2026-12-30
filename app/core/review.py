"""Findings and the review outcome derived from them."""

from dataclasses import dataclass
from enum import StrEnum

from app.core.identifiers import IdentifierProblem
from app.core.receipt import FieldName


class ReviewReason(StrEnum):
    """Why something goes to review. Identifier reasons are in IdentifierProblem."""

    UNPARSED_VALUE = "unparsed_value"
    MISSING_VALUE = "missing_value"
    MISSING_EVIDENCE = "missing_evidence"
    EVIDENCE_NOT_IN_SOURCE = "evidence_not_in_source"
    VALUE_NOT_IN_EVIDENCE = "value_not_in_evidence"
    NET_PAY_MISMATCH = "net_pay_mismatch"
    NO_INCOME_TOTAL = "no_income_total"
    LINE_TOTALS_MISMATCH = "line_totals_mismatch"
    PERIOD_INCOHERENT = "period_incoherent"
    UNREADABLE_DOCUMENT = "unreadable_document"
    NO_READABLE_TEXT = "no_readable_text"
    EXTRACTION_REJECTED = "extraction_rejected"
    REFERENCE_UNREADABLE = "reference_unreadable"
    REFERENCE_MISMATCH = "reference_mismatch"
    EXTRAORDINARY_PAYROLL = "extraordinary_payroll"


# Any other receipt-level reason voids every field, so a reason added later and
# forgotten here withholds the capacity instead of releasing it.
_REASONS_THAT_KEEP_FIELDS = frozenset(
    {ReviewReason.REFERENCE_UNREADABLE, ReviewReason.EXTRAORDINARY_PAYROLL}
)


class ReviewStatus(StrEnum):
    ACCEPTED = "accepted"
    NEEDS_REVIEW = "needs_review"


@dataclass(frozen=True, slots=True)
class Finding:
    """One reason for review. `field` is None when it concerns the whole receipt."""

    field: FieldName | None
    reason: ReviewReason | IdentifierProblem
    rule: str
    line: int | None = None  # position among the lines of that field, from 0

    def __post_init__(self) -> None:
        if not self.rule.strip():
            raise ValueError("a finding must name its rule")

    def covers(self, field: FieldName) -> bool:
        if self.field is None:
            return self.reason not in _REASONS_THAT_KEEP_FIELDS
        return self.field is field


@dataclass(frozen=True, slots=True)
class ReviewOutcome:
    findings: tuple[Finding, ...]

    @property
    def status(self) -> ReviewStatus:
        return ReviewStatus.NEEDS_REVIEW if self.findings else ReviewStatus.ACCEPTED

    def in_review(self, field: FieldName) -> bool:
        return any(finding.covers(field) for finding in self.findings)
