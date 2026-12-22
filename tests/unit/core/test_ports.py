"""Port results and the audit entry: codes, ids and counts, never text from a document."""

from dataclasses import FrozenInstanceError
from typing import get_type_hints

import pytest

from app.core.capacity import WithheldReason
from app.core.identifiers import IdentifierProblem
from app.core.ports import (
    AuditEntry,
    ExtractionRejected,
    ReadFailure,
    ReadFailureCode,
    RejectionCode,
)
from app.core.receipt import ExtractionMeta
from app.core.review import ReviewReason, ReviewStatus

META = ExtractionMeta("model", "v1", input_tokens=900, output_tokens=300, latency_ms=1_200)
DOCUMENT_ID = "0123456789abcdef" * 4


def audit_entry(document_id: str) -> AuditEntry:
    return AuditEntry(
        document_id,
        ReviewStatus.NEEDS_REVIEW,
        review_reasons=(ReviewReason.MISSING_VALUE, IdentifierProblem.RFC_FORMAT),
        fields_in_review=2,
        withheld_reasons=(WithheldReason.REQUIRED_FIELD_IN_REVIEW,),
    )


@pytest.mark.parametrize(
    "failure",
    [
        ReadFailure(ReadFailureCode.UNREADABLE_DOCUMENT),
        ExtractionRejected(RejectionCode.MALFORMED, META),
    ],
    ids=["read failure", "extraction rejected"],
)
def test_a_failure_cannot_be_changed(failure: ReadFailure | ExtractionRejected) -> None:
    with pytest.raises(FrozenInstanceError):
        failure.code = ReadFailureCode.NO_READABLE_TEXT  # type: ignore[misc]


@pytest.mark.parametrize(
    ("result", "fields"),
    [
        (ReadFailure, {"code": ReadFailureCode}),
        (ExtractionRejected, {"code": RejectionCode, "meta": ExtractionMeta}),
        (
            AuditEntry,
            {
                "document_id": str,  # restricted to a hash, see below
                "status": ReviewStatus,
                "review_reasons": tuple[ReviewReason | IdentifierProblem, ...],
                "fields_in_review": int,
                "withheld_reasons": tuple[WithheldReason, ...],
            },
        ),
    ],
)
def test_no_field_can_carry_text_from_a_document(result: type, fields: dict[str, object]) -> None:
    # Fails on purpose when a field is added: check first that it cannot leak data.
    assert get_type_hints(result) == fields


@pytest.mark.parametrize("code", ReadFailureCode)
def test_every_read_failure_is_a_review_reason(code: ReadFailureCode) -> None:
    assert ReviewReason(code).value == code.value


def test_an_audit_entry_is_identified_by_a_hash() -> None:
    assert audit_entry(DOCUMENT_ID).document_id == DOCUMENT_ID


@pytest.mark.parametrize(
    "document_id", ["ZUQX850230AB4", "", DOCUMENT_ID.upper(), DOCUMENT_ID + "\n"]
)
def test_an_audit_entry_rejects_any_other_id_without_repeating_it(document_id: str) -> None:
    with pytest.raises(ValueError) as error:
        audit_entry(document_id)

    assert str(error.value) == "the document id is not a SHA-256"
