"""The use case: read a receipt, extract it, review it and compute its discount capacity.

The LLM only reads. What is accepted, and whether there is a capacity, is decided by the
rules and the policy this use case is given.
"""

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.capacity import (
    CapacityCalculated,
    CapacityPolicy,
    CapacityWithheld,
    discount_capacity,
)
from app.core.normalization import normalize
from app.core.ports import (
    AuditEntry,
    AuditLog,
    DocumentReader,
    ExtractionRejected,
    FieldExtractor,
    ReadFailure,
)
from app.core.receipt import (
    ExtractedField,
    FieldName,
    RawExtraction,
    Receipt,
    ReferenceReceipt,
    ReferenceUnreadable,
)
from app.core.review import Finding, ReviewOutcome, ReviewReason
from app.core.validation.rule import RuleContext, ValidationRule

_LOG = logging.getLogger(__name__)

# Stands in for a receipt none of whose values were accepted.
_EMPTY_RECEIPT = Receipt(
    employee_name=ExtractedField(FieldName.EMPLOYEE_NAME),
    employee_rfc=ExtractedField(FieldName.EMPLOYEE_RFC),
    employee_curp=ExtractedField(FieldName.EMPLOYEE_CURP),
    employer_name=ExtractedField(FieldName.EMPLOYER_NAME),
    period_start=ExtractedField(FieldName.PERIOD_START),
    period_end=ExtractedField(FieldName.PERIOD_END),
    payroll_type=ExtractedField(FieldName.PAYROLL_TYPE),
    total_earnings=ExtractedField(FieldName.TOTAL_EARNINGS),
    total_deductions=ExtractedField(FieldName.TOTAL_DEDUCTIONS),
    net_pay=ExtractedField(FieldName.NET_PAY),
    total_other_payments=ExtractedField(FieldName.TOTAL_OTHER_PAYMENTS),
    lines=(),
)


@dataclass(frozen=True, slots=True)
class ReceiptAnalysis:
    """Everything the analyst sees. `receipt` is empty when no value was accepted."""

    document_id: str  # SHA-256 of the file, which exists even when it cannot be read
    extraction: RawExtraction | ExtractionRejected | None  # None: the LLM was not called
    receipt: Receipt
    outcome: ReviewOutcome
    capacity: CapacityCalculated | CapacityWithheld


class AnalysisFailed(Exception):
    """An unexpected error, reduced to what may be shown: the document and the error type."""

    def __init__(self, document_id: str, error_type: str) -> None:
        super().__init__(f"analysis of document {document_id} failed: {error_type}")
        self.error_type = error_type


class AnalyzeReceipt:
    def __init__(
        self,
        reader: DocumentReader,
        extractor: FieldExtractor,
        rules: Sequence[ValidationRule],
        policy: CapacityPolicy,
        audit: AuditLog,
    ) -> None:
        self._reader = reader
        self._extractor = extractor
        self._rules = tuple(rules)
        self._policy = policy
        self._audit = audit

    def execute(
        self,
        content: bytes,
        reference: ReferenceReceipt | ReferenceUnreadable | None = None,
    ) -> ReceiptAnalysis:
        """Analyze one document, compared with its XML when `reference` holds one.

        Any unexpected error is logged and raised as AnalysisFailed.
        """
        document_id = hashlib.sha256(content).hexdigest()
        try:
            return self._analyze(document_id, content, reference)
        except Exception as error:
            error_type = type(error).__name__
        # Raised outside the except block, so the original error is not chained to this one:
        # its message may repeat data of the receipt.
        _LOG.error("analysis of document %s failed: %s", document_id, error_type)
        raise AnalysisFailed(document_id, error_type)

    def _analyze(
        self,
        document_id: str,
        content: bytes,
        reference: ReferenceReceipt | ReferenceUnreadable | None,
    ) -> ReceiptAnalysis:
        readable = reference if isinstance(reference, ReferenceReceipt) else None
        extraction, receipt, findings = self._read(content, readable)
        if isinstance(reference, ReferenceUnreadable):
            unreadable = Finding(None, ReviewReason.REFERENCE_UNREADABLE, "reference_reading")
            findings = (*findings, unreadable)
        outcome = ReviewOutcome(findings)
        capacity = discount_capacity(receipt, outcome, self._policy)
        self._audit.record(_audit_entry(document_id, outcome, capacity))
        return ReceiptAnalysis(document_id, extraction, receipt, outcome, capacity)

    def _read(
        self, content: bytes, reference: ReferenceReceipt | None
    ) -> tuple[RawExtraction | ExtractionRejected | None, Receipt, tuple[Finding, ...]]:
        document = self._reader.read(content)
        if isinstance(document, ReadFailure):
            unread = Finding(None, ReviewReason(document.code), "document_reading")
            return None, _EMPTY_RECEIPT, (unread,)

        extraction = self._extractor.extract(document)
        if isinstance(extraction, ExtractionRejected):
            rejected = Finding(None, ReviewReason.EXTRACTION_REJECTED, "extraction_contract")
            return extraction, _EMPTY_RECEIPT, (rejected,)

        receipt, unparsed = normalize(extraction)
        ctx = RuleContext(receipt, document, reference)
        reported = (finding for rule in self._rules for finding in rule.check(ctx))
        return extraction, receipt, (*unparsed, *reported)


def _audit_entry(
    document_id: str, outcome: ReviewOutcome, capacity: CapacityCalculated | CapacityWithheld
) -> AuditEntry:
    return AuditEntry(
        document_id,
        outcome.status,
        review_reasons=tuple(dict.fromkeys(finding.reason for finding in outcome.findings)),
        fields_in_review=sum(outcome.in_review(field) for field in FieldName),
        withheld_reasons=capacity.reasons if isinstance(capacity, CapacityWithheld) else (),
    )
