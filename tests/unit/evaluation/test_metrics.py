"""The metrics: what counts as a value, when it is wrong and whether somebody would review it."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from app.core.analyze_receipt import ReceiptAnalysis
from app.core.capacity import CapacityWithheld
from app.core.money import Money
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import (
    ExtractedField,
    ExtractionMeta,
    FieldName,
    LineKind,
    PayrollLine,
    Receipt,
)
from app.core.review import Finding, ReviewOutcome, ReviewReason
from app.infrastructure.spend_guard import TokenPrice
from eval.corpus.tamper import TAMPERINGS
from eval.metrics import (
    EvaluatedReceipt,
    FieldMetrics,
    Latency,
    Metrics,
    Share,
    compute_metrics,
)
from tests.receipts import CLEAN_EXTRACTION, CLEAN_RECEIPT, CLEAN_REFERENCE

RFC = FieldName.EMPLOYEE_RFC
OTHER_TOTAL = FieldName.TOTAL_OTHER_PAYMENTS
DEDUCTIONS = FieldName.DEDUCTION_LINES
EARNING, ISR, LOAN, TRAVEL = CLEAN_RECEIPT.lines

# USD 1 and USD 5 per million tokens.
PRICES = {"model": TokenPrice(input=1_000_000, output=5_000_000)}

RFC_FINDING = Finding(RFC, ReviewReason.VALUE_NOT_IN_EVIDENCE, "evidence")


def evaluated(receipt: Receipt = CLEAN_RECEIPT, *findings: Finding) -> EvaluatedReceipt:
    analysis = ReceiptAnalysis(
        "0" * 64, CLEAN_EXTRACTION, receipt, ReviewOutcome(findings), CapacityWithheld((), ())
    )
    return EvaluatedReceipt("nomina-001", analysis, CLEAN_REFERENCE, tampering=None)


def measure(*receipts: EvaluatedReceipt) -> Metrics:
    return compute_metrics(receipts, PRICES)


def with_text(name: FieldName, value: str | None) -> Receipt:
    changes: dict[str, Any] = {name: ExtractedField(name, value, value, value)}
    return replace(CLEAN_RECEIPT, **changes)


def with_lines(*lines: PayrollLine) -> Receipt:
    return replace(CLEAN_RECEIPT, lines=lines)


def counts(metrics: FieldMetrics) -> tuple[int, int, int, int]:
    """Correct, in review, wrong and accepted, and all values."""
    shares = (metrics.accuracy, metrics.in_review, metrics.wrong_accepted)
    (total,) = {share.total for share in shares}
    correct, in_review, wrong_accepted = (share.count for share in shares)
    return correct, in_review, wrong_accepted, total


def test_errors_in_and_out_of_review() -> None:
    wrong = with_text(RFC, "ZUQX850230AB5")

    rfc = measure(*[evaluated()] * 8, evaluated(wrong, RFC_FINDING), evaluated(wrong)).fields[RFC]

    assert (rfc.accuracy.percent, rfc.in_review.percent, rfc.wrong_accepted.percent) == (80, 10, 10)


def test_a_receipt_without_errors_is_correct_in_every_field() -> None:
    fields = measure(evaluated()).fields

    assert {name: counts(metrics) for name, metrics in fields.items()} == {
        name: (2, 0, 0, 2) if name is DEDUCTIONS else (1, 0, 0, 1) for name in FieldName
    }


def test_a_correct_value_in_review_is_not_an_error() -> None:
    assert counts(measure(evaluated(CLEAN_RECEIPT, RFC_FINDING)).fields[RFC]) == (1, 1, 0, 1)


def test_a_missing_value_is_wrong() -> None:
    assert counts(measure(evaluated(with_text(RFC, None))).fields[RFC]) == (0, 0, 1, 1)


def test_a_printed_value_that_was_not_parsed_is_wrong() -> None:
    unread = replace(CLEAN_RECEIPT, net_pay=ExtractedField(FieldName.NET_PAY, "10,0O0.00"))

    assert counts(measure(evaluated(unread)).fields[FieldName.NET_PAY]) == (0, 0, 1, 1)


@pytest.mark.parametrize(
    ("returned", "expected_counts"),
    [
        pytest.param(ExtractedField(OTHER_TOTAL), (0, 0, 0, 0), id="absent as expected"),
        pytest.param(ExtractedField(OTHER_TOTAL, "1.00", Money(100)), (0, 0, 1, 1), id="invented"),
        pytest.param(ExtractedField(OTHER_TOTAL, "N/A"), (0, 0, 1, 1), id="invented and unread"),
    ],
)
def test_a_value_that_was_not_expected_counts_only_when_it_is_returned(
    returned: ExtractedField[Money], expected_counts: tuple[int, int, int, int]
) -> None:
    receipt = evaluated(replace(CLEAN_RECEIPT, total_other_payments=returned))
    receipt = replace(receipt, expected=replace(CLEAN_REFERENCE, total_other_payments=None))

    assert counts(measure(receipt).fields[OTHER_TOTAL]) == expected_counts


@pytest.mark.parametrize(
    ("name", "returned", "correct"),
    [
        (FieldName.EMPLOYER_NAME, "Manufacturas  Zylthera", True),
        (FieldName.EMPLOYER_NAME, "MANUFACTURAS ZYLTERA", False),
        (RFC, "zuqx850230ab4", True),
        (RFC, "ZUQX850230ÁB4", False),
    ],
)
def test_names_are_compared_without_accents_and_identifiers_only_without_case(
    name: FieldName, returned: str, correct: bool
) -> None:
    metrics = measure(evaluated(with_text(name, returned))).fields[name]

    assert metrics.accuracy == Share(int(correct), 1)


@pytest.mark.parametrize(
    "change",
    [{"sat_code": "010"}, {"concept": "PRESTACIÓN"}, {"amount": Money(200_001)}, {"amount": None}],
    ids=["code", "concept", "cents", "unread amount"],
)
def test_a_line_with_one_wrong_part_is_one_wrong_value(change: dict[str, Any]) -> None:
    receipt = with_lines(EARNING, ISR, replace(LOAN, **change), TRAVEL)

    assert counts(measure(evaluated(receipt)).fields[DEDUCTIONS]) == (1, 0, 1, 2)


def test_a_line_in_the_wrong_list_is_missing_from_one_and_invented_in_the_other() -> None:
    moved = replace(TRAVEL, kind=LineKind.EARNING)

    fields = measure(evaluated(with_lines(EARNING, ISR, LOAN, moved))).fields

    assert counts(fields[FieldName.OTHER_PAYMENT_LINES]) == (0, 0, 1, 1)
    assert counts(fields[FieldName.EARNING_LINES]) == (1, 0, 1, 2)


def test_lines_match_in_any_order_and_each_expected_line_only_once() -> None:
    fields = measure(evaluated(with_lines(EARNING, LOAN, ISR, ISR, TRAVEL))).fields

    assert counts(fields[DEDUCTIONS]) == (2, 0, 1, 3)


@pytest.mark.parametrize(
    ("line", "expected_counts"),
    [
        pytest.param(None, (1, 2, 0, 2), id="the whole list"),
        pytest.param(0, (1, 1, 0, 2), id="the wrong line"),
        pytest.param(1, (1, 1, 1, 2), id="the other line"),
    ],
)
def test_a_finding_covers_its_line_or_the_whole_list(
    line: int | None, expected_counts: tuple[int, int, int, int]
) -> None:
    receipt = with_lines(EARNING, replace(ISR, amount=Money(1)), LOAN, TRAVEL)
    finding = Finding(DEDUCTIONS, ReviewReason.VALUE_NOT_IN_EVIDENCE, "evidence", line)

    assert counts(measure(evaluated(receipt, finding)).fields[DEDUCTIONS]) == expected_counts


@pytest.mark.parametrize(("line", "expected_counts"), [(None, (1, 2, 0, 2)), (0, (1, 1, 1, 2))])
def test_a_missing_line_is_in_review_only_with_its_whole_list(
    line: int | None, expected_counts: tuple[int, int, int, int]
) -> None:
    finding = Finding(DEDUCTIONS, ReviewReason.LINE_TOTALS_MISMATCH, "line_totals", line)

    fields = measure(evaluated(with_lines(EARNING, ISR, TRAVEL), finding)).fields

    assert counts(fields[DEDUCTIONS]) == expected_counts


@pytest.mark.parametrize(
    ("reason", "in_review"),
    [(ReviewReason.EXTRACTION_REJECTED, 2), (ReviewReason.EXTRAORDINARY_PAYROLL, 0)],
)
def test_a_finding_on_the_whole_receipt_covers_its_values_only_when_it_voids_them(
    reason: ReviewReason, in_review: int
) -> None:
    metrics = measure(evaluated(CLEAN_RECEIPT, Finding(None, reason, "rule")))

    assert counts(metrics.fields[DEDUCTIONS]) == (2, in_review, 0, 2)
    assert metrics.receipts_in_review == Share(1, 1)


def test_the_share_of_receipts_sent_to_review() -> None:
    receipts = [evaluated(), evaluated(CLEAN_RECEIPT, RFC_FINDING), evaluated(), evaluated()]

    assert measure(*receipts).receipts_in_review == Share(1, 4)


def test_a_share_of_nothing_has_no_percentage() -> None:
    assert Share(0, 0).percent is None


NET_PAY_ALTERED = next(label for label in TAMPERINGS if label.kind == "net_pay_altered")
CAUGHT = tuple(
    Finding(field, ReviewReason.NET_PAY_MISMATCH, "net_pay") for field in NET_PAY_ALTERED.fields
)


def tampered(*findings: Finding) -> EvaluatedReceipt:
    return replace(evaluated(CLEAN_RECEIPT, *findings), tampering=NET_PAY_ALTERED)


def test_one_tampered_receipt_missed() -> None:
    metrics = measure(*[tampered(*CAUGHT)] * 3, tampered())

    assert metrics.tampered_detected == Share(3, 4)


@pytest.mark.parametrize(
    ("findings", "detected"),
    [
        pytest.param((*CAUGHT, RFC_FINDING), 1, id="another finding too"),
        pytest.param(CAUGHT[1:], 0, id="one labelled field accepted"),
        pytest.param([replace(found, rule="evidence") for found in CAUGHT], 0, id="another rule"),
        pytest.param(
            [Finding(None, ReviewReason.EXTRACTION_REJECTED, "extraction_contract")],
            0,
            id="nothing was extracted",
        ),
    ],
)
def test_a_tampering_is_detected_by_its_rule_in_all_its_fields(
    findings: list[Finding], detected: int
) -> None:
    assert measure(tampered(*findings)).tampered_detected == Share(detected, 1)


def test_tampered_receipts_stay_out_of_the_extraction_metrics() -> None:
    metrics = measure(evaluated(), tampered(*CAUGHT))

    assert metrics.receipts_in_review == Share(0, 1)
    assert counts(metrics.fields[FieldName.NET_PAY]) == (1, 0, 0, 1)
    assert metrics.tampered_detected == Share(1, 1)


def called(input_tokens: int, output_tokens: int, latency_ms: int = 0) -> EvaluatedReceipt:
    meta = ExtractionMeta("model", "v1", input_tokens, output_tokens, latency_ms)
    receipt = evaluated()
    extraction = replace(CLEAN_EXTRACTION, meta=meta)
    return replace(receipt, analysis=replace(receipt.analysis, extraction=extraction))


def rejected(receipt: EvaluatedReceipt) -> EvaluatedReceipt:
    assert receipt.analysis.extraction is not None
    extraction = ExtractionRejected(RejectionCode.MALFORMED, receipt.analysis.extraction.meta)
    return replace(receipt, analysis=replace(receipt.analysis, extraction=extraction))


def test_cost_from_recorded_tokens() -> None:
    cost = measure(called(2_000, 500)).cost

    assert (cost.total_usd, cost.mean_usd) == (Decimal("0.0045"), Decimal("0.0045"))


def test_the_cost_is_not_rounded_per_call() -> None:
    # Half a micro-USD per call, which the ledger would round up to one.
    prices = {"model": TokenPrice(input=500_000, output=0)}

    cost = compute_metrics([called(1, 0), called(1, 0), called(2, 0)], prices).cost

    assert cost.total_usd == Decimal("0.000002")
    assert cost.mean_usd == Decimal("0.000002") / 3


def test_every_paid_call_counts_rejected_or_tampered() -> None:
    metrics = measure(
        called(1_000, 0, latency_ms=1),
        rejected(called(2_000, 0, latency_ms=2)),
        replace(called(3_000, 0, latency_ms=3), tampering=NET_PAY_ALTERED),
    )

    assert (metrics.cost.total_usd, metrics.cost.mean_usd) == (Decimal("0.006"), Decimal("0.002"))
    assert metrics.latency == Latency(p50_ms=2, p95_ms=3)


@pytest.mark.parametrize(
    ("calls", "latency"),
    [(1, Latency(100, 100)), (20, Latency(1_000, 1_900)), (30, Latency(1_500, 2_900))],
)
def test_latency_percentiles_are_recorded_times(calls: int, latency: Latency) -> None:
    receipts = [called(0, 0, latency_ms=100 * number) for number in range(calls, 0, -1)]

    assert measure(*receipts).latency == latency
