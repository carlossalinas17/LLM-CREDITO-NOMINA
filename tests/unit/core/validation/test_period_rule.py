"""Period rule: two real calendar dates, the start on or before the end."""

from dataclasses import replace
from datetime import date

import pytest

from app.core.receipt import FieldName, Receipt
from app.core.review import Finding, ReviewReason
from app.core.validation.period_rule import PeriodRule
from tests.receipts import CLEAN_RECEIPT, findings_of

FIRST = date(2026, 11, 1)
LAST = date(2026, 11, 15)


def with_period(start: date | None, end: date | None) -> Receipt:
    return replace(
        CLEAN_RECEIPT,
        period_start=replace(CLEAN_RECEIPT.period_start, value=start),
        period_end=replace(CLEAN_RECEIPT.period_end, value=end),
    )


@pytest.mark.parametrize(("start", "end"), [(FIRST, LAST), (FIRST, FIRST)])
def test_a_coherent_period_passes(start: date, end: date) -> None:
    assert findings_of(PeriodRule(), with_period(start, end)) == []


@pytest.mark.parametrize(
    ("start", "end"),
    [(LAST, FIRST), (None, LAST), (FIRST, None)],
    ids=["reversed", "impossible start", "impossible end"],  # February 30 has no date value
)
def test_an_incoherent_period_sends_both_dates_to_review(
    start: date | None, end: date | None
) -> None:
    assert findings_of(PeriodRule(), with_period(start, end)) == [
        Finding(FieldName.PERIOD_START, ReviewReason.PERIOD_INCOHERENT, "period"),
        Finding(FieldName.PERIOD_END, ReviewReason.PERIOD_INCOHERENT, "period"),
    ]
