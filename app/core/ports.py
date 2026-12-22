"""What the core needs from the outside, and the values a failed call returns.

A failure is a value with a code, not an exception: the caller has to handle it, and
no message text can carry personal data out of an adapter.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.core.capacity import WithheldReason
from app.core.document import DocumentText
from app.core.identifiers import IdentifierProblem
from app.core.receipt import ExtractionMeta, RawExtraction
from app.core.review import ReviewReason, ReviewStatus

_SHA256 = re.compile(r"[0-9a-f]{64}")


class ReadFailureCode(StrEnum):
    """Why no text was read; the value is the name of the review reason."""

    UNREADABLE_DOCUMENT = ReviewReason.UNREADABLE_DOCUMENT
    NO_READABLE_TEXT = ReviewReason.NO_READABLE_TEXT


class RejectionCode(StrEnum):
    """How a response broke the extraction schema."""

    MALFORMED = "malformed"
    EXTRA_FIELD = "extra_field"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True, slots=True)
class ReadFailure:
    code: ReadFailureCode


@dataclass(frozen=True, slots=True)
class ExtractionRejected:
    """No value of the response is accepted. The call still has its cost."""

    code: RejectionCode
    meta: ExtractionMeta


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One analysis: ids, codes and counts only, never a value of the receipt."""

    document_id: str  # SHA-256 in lowercase hexadecimal
    status: ReviewStatus
    review_reasons: tuple[ReviewReason | IdentifierProblem, ...]
    fields_in_review: int
    withheld_reasons: tuple[WithheldReason, ...]  # empty when the capacity was calculated

    def __post_init__(self) -> None:
        if _SHA256.fullmatch(self.document_id) is None:
            raise ValueError("the document id is not a SHA-256")


class DocumentReader(Protocol):
    def read(self, content: bytes) -> DocumentText | ReadFailure: ...


class FieldExtractor(Protocol):
    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected: ...


class AuditLog(Protocol):
    def record(self, entry: AuditEntry) -> None: ...
