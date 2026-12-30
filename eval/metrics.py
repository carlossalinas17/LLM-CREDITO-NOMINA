"""How well the corpus was extracted, counted against the values of its XML.

A wrong value that nobody would review is the error that matters, so it has its own share.
Tampered receipts are scored apart, by whether their falsification was caught.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.core.analyze_receipt import ReceiptAnalysis
from app.core.receipt import (
    ExtractionMeta,
    FieldName,
    LineKind,
    PayrollLine,
    ReferenceReceipt,
)
from app.core.review import ReviewOutcome, ReviewStatus
from app.core.words import folded_words
from app.infrastructure.spend_guard import TokenPrice
from eval.corpus.tamper import Tampering

_NAMES = frozenset({FieldName.EMPLOYEE_NAME, FieldName.EMPLOYER_NAME})


@dataclass(frozen=True, slots=True)
class EvaluatedReceipt:
    """One receipt of the corpus: what the use case returned and what it should have read."""

    id: str
    analysis: ReceiptAnalysis
    expected: ReferenceReceipt
    tampering: Tampering | None


@dataclass(frozen=True, slots=True)
class Share:
    count: int
    total: int

    @property
    def percent(self) -> float | None:
        """None when there is nothing to divide by, which is not zero percent."""
        return 100 * self.count / self.total if self.total else None


@dataclass(frozen=True, slots=True)
class FieldMetrics:
    """Three shares of all the values of one field."""

    accuracy: Share
    in_review: Share
    wrong_accepted: Share  # wrong and not sent to review


@dataclass(frozen=True, slots=True)
class Cost:
    """What the recorded calls cost. The total is exact; only the mean is divided."""

    total_usd: Decimal
    calls: int

    @property
    def mean_usd(self) -> Decimal:
        return self.total_usd / self.calls


@dataclass(frozen=True, slots=True)
class Latency:
    """Time of the recorded model calls. Reading the document is not included."""

    p50_ms: int
    p95_ms: int


@dataclass(frozen=True, slots=True)
class Metrics:
    """The first two cover the untampered receipts; cost and latency, every recorded call."""

    fields: Mapping[FieldName, FieldMetrics]
    receipts_in_review: Share
    tampered_detected: Share
    cost: Cost
    latency: Latency


@dataclass(frozen=True, slots=True)
class _Value:
    correct: bool
    in_review: bool


def compute_metrics(
    receipts: Sequence[EvaluatedReceipt], prices: Mapping[str, TokenPrice]
) -> Metrics:
    """Measure one run of the corpus, which must have at least one model call."""
    clean = [receipt for receipt in receipts if receipt.tampering is None]
    calls = [
        receipt.analysis.extraction.meta for receipt in receipts if receipt.analysis.extraction
    ]
    return Metrics(
        fields=_field_metrics(clean),
        receipts_in_review=_share(
            [receipt.analysis.outcome.status is ReviewStatus.NEEDS_REVIEW for receipt in clean]
        ),
        tampered_detected=_share(
            [
                _is_detected(receipt.analysis.outcome, receipt.tampering)
                for receipt in receipts
                if receipt.tampering is not None
            ]
        ),
        cost=cost_of(calls, prices),
        latency=latency_of(calls),
    )


def _share(flags: Sequence[bool]) -> Share:
    return Share(sum(flags), len(flags))


def _field_metrics(receipts: Sequence[EvaluatedReceipt]) -> dict[FieldName, FieldMetrics]:
    values: dict[FieldName, list[_Value]] = {name: [] for name in FieldName}
    for receipt in receipts:
        for name, value in _header_values(receipt):
            values[name].append(value)
        for kind in LineKind:
            values[kind.field].extend(_line_values(receipt, kind))
    return {
        name: FieldMetrics(
            accuracy=_share([value.correct for value in scored]),
            in_review=_share([value.in_review for value in scored]),
            wrong_accepted=_share([not (value.correct or value.in_review) for value in scored]),
        )
        for name, scored in values.items()
    }


def _header_values(receipt: EvaluatedReceipt) -> Iterator[tuple[FieldName, _Value]]:
    """A field that was neither expected nor returned has no value to count."""
    for field in receipt.analysis.receipt.header:
        # The reference names its attributes like the fields.
        expected: object = getattr(receipt.expected, field.name)
        if expected is None and field.is_absent:
            continue
        correct = field.value is not None and (
            _comparable(field.name, field.value) == _comparable(field.name, expected)
        )
        yield field.name, _Value(correct, receipt.analysis.outcome.in_review(field.name))


def _comparable(name: FieldName, value: object) -> object:
    """Names lose case and accents, identifiers only case. Amounts and dates stay as they are."""
    if not isinstance(value, str):
        return value
    return folded_words(value) if name in _NAMES else value.upper()


def _line_values(receipt: EvaluatedReceipt, kind: LineKind) -> Iterator[_Value]:
    """Pair equal lines in any order, then the rest one to one: a misread line is one error.

    What is left over is a missing line or an invented one.
    """
    outcome = receipt.analysis.outcome
    missing = [_line_key(line) for line in receipt.expected.lines if line.kind is kind]
    wrong: list[_Value] = []
    for position, line in enumerate(receipt.analysis.receipt.lines_of(kind)):
        in_review = _in_review(outcome, kind.field, position)
        if (key := _line_key(line)) in missing:
            missing.remove(key)
            yield _Value(True, in_review)
        else:
            wrong.append(_Value(False, in_review))
    yield from wrong
    # A missing line has no position, so only a finding on the whole list covers it.
    unpaired = len(missing) - len(wrong)
    yield from [_Value(False, _in_review(outcome, kind.field, None))] * unpaired


def _line_key(line: PayrollLine) -> tuple[object, ...]:
    return line.sat_code, folded_words(line.concept or ""), line.amount


def _in_review(outcome: ReviewOutcome, field: FieldName, position: int | None) -> bool:
    return any(
        finding.covers(field) and finding.line in (None, position) for finding in outcome.findings
    )


def _is_detected(outcome: ReviewOutcome, tampering: Tampering) -> bool:
    """The labelled rule must flag every labelled field. Being in review for less is a miss."""
    flagged = {finding.field for finding in outcome.findings if finding.rule == tampering.rule}
    return flagged.issuperset(tampering.fields)


def cost_of(calls: Sequence[ExtractionMeta], prices: Mapping[str, TokenPrice]) -> Cost:
    """Add up the recorded tokens at the published prices. The policy questions use it too."""
    # Tokens times micro-USD per million tokens: integers, in millionths of a micro-USD.
    # TokenPrice.cost is for the budget: it rounds every call up.
    total = sum(
        call.input_tokens * prices[call.model_id].input
        + call.output_tokens * prices[call.model_id].output
        for call in calls
    )
    return Cost(Decimal(total).scaleb(-12), len(calls))


def latency_of(calls: Sequence[ExtractionMeta]) -> Latency:
    """Measure the recorded times. There must be at least one call."""
    ordered = sorted(call.latency_ms for call in calls)

    def percentile(percent: int) -> int:
        """Nearest rank: the smallest recorded time that covers that percentage of the calls."""
        return ordered[-(-percent * len(ordered) // 100) - 1]

    return Latency(percentile(50), percentile(95))
