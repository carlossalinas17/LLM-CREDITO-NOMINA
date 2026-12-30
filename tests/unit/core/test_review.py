"""Document text and the review outcome derived from findings."""

import pytest

from app.core.document import DocumentText
from app.core.receipt import FieldName
from app.core.review import Finding, ReviewOutcome, ReviewReason, ReviewStatus

NET_PAY_FINDING = Finding(FieldName.NET_PAY, ReviewReason.MISSING_EVIDENCE, "evidence")


@pytest.mark.parametrize("text", ["", " \n\t"])
def test_document_text_is_never_empty(text: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        DocumentText(text)


def test_document_text_exposes_its_sha256() -> None:
    # Published SHA-256 test vector for "abc" (FIPS 180-2).
    expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    assert DocumentText("abc").sha256 == expected


def test_a_receipt_without_findings_is_accepted() -> None:
    outcome = ReviewOutcome(findings=())

    assert outcome.status is ReviewStatus.ACCEPTED
    assert not any(outcome.in_review(field) for field in FieldName)


def test_a_field_finding_sends_only_that_field_to_review() -> None:
    outcome = ReviewOutcome(findings=(NET_PAY_FINDING,))

    assert outcome.status is ReviewStatus.NEEDS_REVIEW
    assert [field for field in FieldName if outcome.in_review(field)] == [FieldName.NET_PAY]


@pytest.mark.parametrize(
    "reason",
    [
        ReviewReason.UNREADABLE_DOCUMENT,
        ReviewReason.NO_READABLE_TEXT,
        ReviewReason.EXTRACTION_REJECTED,
    ],
)
def test_a_voiding_finding_covers_every_field(reason: ReviewReason) -> None:
    outcome = ReviewOutcome(findings=(Finding(None, reason, "document_reading"),))

    assert outcome.status is ReviewStatus.NEEDS_REVIEW
    assert all(outcome.in_review(field) for field in FieldName)


@pytest.mark.parametrize(
    "reason", [ReviewReason.REFERENCE_UNREADABLE, ReviewReason.EXTRAORDINARY_PAYROLL]
)
def test_other_receipt_findings_leave_the_fields_as_they_were(reason: ReviewReason) -> None:
    outcome = ReviewOutcome(findings=(Finding(None, reason, "some_rule"), NET_PAY_FINDING))

    assert outcome.status is ReviewStatus.NEEDS_REVIEW
    assert [field for field in FieldName if outcome.in_review(field)] == [FieldName.NET_PAY]


@pytest.mark.parametrize("rule", ["", " "])
def test_every_finding_names_its_rule(rule: str) -> None:
    with pytest.raises(ValueError, match="rule"):
        Finding(FieldName.NET_PAY, ReviewReason.MISSING_VALUE, rule)
