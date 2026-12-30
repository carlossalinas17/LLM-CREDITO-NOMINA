"""The Spanish labels: each value that can be shown has one, and no two are read as the same."""

from app.core.receipt import FieldName
from app.labels import FIELD_LABELS


def test_every_field_has_its_own_label() -> None:
    labels = [FIELD_LABELS[name] for name in FieldName]

    assert all(label.strip() for label in labels)
    assert len(set(labels)) == len(FieldName)


def test_a_label_is_what_the_analyst_reads_and_not_the_name_in_the_code() -> None:
    assert FIELD_LABELS[FieldName.NET_PAY] == "Neto a pagar"
    assert FIELD_LABELS[FieldName.OTHER_PAYMENT_LINES] == "Renglones de otros pagos"
