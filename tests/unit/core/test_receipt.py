"""Receipt entities: required fields, printed values and the evidence of each value."""

import pytest

from app.core.money import Money
from app.core.receipt import REQUIRED_FIELDS, ExtractedField, FieldName, LineKind, PayrollLine


def test_only_other_payments_are_optional() -> None:
    optional = {FieldName.TOTAL_OTHER_PAYMENTS, FieldName.OTHER_PAYMENT_LINES}

    assert set(FieldName) - REQUIRED_FIELDS == optional
    assert len(REQUIRED_FIELDS) == 12


@pytest.mark.parametrize("raw", [None, "  "])
def test_a_value_needs_the_text_it_was_read_from(raw: str | None) -> None:
    with pytest.raises(ValueError, match="printed text") as error:
        ExtractedField(FieldName.EMPLOYEE_NAME, raw=raw, value="XANDREL")

    assert "XANDREL" not in str(error.value)


def test_printed_text_that_was_not_parsed_keeps_no_value() -> None:
    field = ExtractedField[Money](FieldName.NET_PAY, raw="10.000,00")

    assert not field.is_absent
    assert field.value is None


@pytest.mark.parametrize(
    ("kind", "field", "printed_values"),
    [
        (LineKind.EARNING, FieldName.EARNING_LINES, ("CONCEPTO", "900.00")),
        (LineKind.DEDUCTION, FieldName.DEDUCTION_LINES, (None, "CONCEPTO", "900.00")),
        (LineKind.OTHER_PAYMENT, FieldName.OTHER_PAYMENT_LINES, ("CONCEPTO", "900.00")),
    ],
)
def test_only_a_deduction_line_needs_a_sat_code(
    kind: LineKind, field: FieldName, printed_values: tuple[str | None, ...]
) -> None:
    line = PayrollLine(kind, concept="CONCEPTO", amount=Money(90_000), printed_amount="900.00")

    assert kind.field is field
    assert line.printed_values == printed_values
