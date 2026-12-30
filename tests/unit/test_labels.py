"""The Spanish labels: each value that can be shown has one, and no two are read as the same."""

from collections.abc import Iterable, Mapping

import pytest

from app.core.capacity import WithheldReason
from app.core.identifiers import IdentifierProblem
from app.core.receipt import FieldName
from app.core.review import ReviewReason
from app.labels import (
    ERROR_LABELS,
    FIELD_LABELS,
    MODE_LABELS,
    ORIGIN_LABELS,
    REVIEW_REASON_LABELS,
    SAMPLE_LABELS,
    WITHHELD_REASON_LABELS,
)
from app.settings import DEMO_SAMPLES, ErrorCode, Mode, Origin


@pytest.mark.parametrize(
    ("labels", "shown"),
    [
        pytest.param(FIELD_LABELS, FieldName, id="field"),
        pytest.param(REVIEW_REASON_LABELS, (*ReviewReason, *IdentifierProblem), id="review reason"),
        pytest.param(WITHHELD_REASON_LABELS, WithheldReason, id="withheld reason"),
        pytest.param(ORIGIN_LABELS, Origin, id="origin"),
        pytest.param(MODE_LABELS, Mode, id="mode"),
        pytest.param(ERROR_LABELS, ErrorCode, id="error"),
        pytest.param(SAMPLE_LABELS, DEMO_SAMPLES, id="demo sample"),
    ],
)
def test_every_value_that_is_shown_has_its_own_label(
    labels: Mapping[str, str], shown: Iterable[str]
) -> None:
    values = list(shown)

    assert values
    assert set(labels) == set(values)
    assert all(label.strip() for label in labels.values())
    assert len(set(labels.values())) == len(values)


def test_a_label_is_what_the_analyst_reads_and_not_the_name_in_the_code() -> None:
    assert FIELD_LABELS[FieldName.NET_PAY] == "Neto a pagar"
    assert FIELD_LABELS[FieldName.OTHER_PAYMENT_LINES] == "Renglones de otros pagos"


def test_the_origin_is_named_as_the_page_shows_it() -> None:
    assert ORIGIN_LABELS[Origin.RECORDED] == "Respuesta grabada"
    assert ORIGIN_LABELS[Origin.LIVE] == "Respuesta en vivo"
