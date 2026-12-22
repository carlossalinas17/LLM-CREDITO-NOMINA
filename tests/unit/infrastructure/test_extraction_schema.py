"""The schema and the prompt sent to the model, and what is accepted from its response."""

import json
from collections.abc import Iterator
from typing import Any

import pytest

from app.core.document import DocumentText
from app.core.money import Money
from app.core.normalization import normalize
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import FieldName, LineKind, RawExtraction, RawField
from app.infrastructure import extraction_schema
from app.infrastructure.extraction_schema import (
    EXTRACTION_SCHEMA,
    parse_response,
    prompt_sha256,
    user_message,
)
from tests.receipts import CLEAN_EXTRACTION, SOURCE_TEXT

META = CLEAN_EXTRACTION.meta


def response_of(extraction: RawExtraction) -> dict[str, Any]:
    """The JSON that a model would return for that extraction."""
    header = {
        name: {"value": field.value, "evidence": field.evidence}
        for name, field in extraction.header.items()
    }
    lines: dict[str, list[dict[str, str | None]]] = {kind.value: [] for kind in LineKind}
    for line in extraction.lines:
        code = {"sat_code": line.sat_code} if line.kind is LineKind.DEDUCTION else {}
        values = {"concept": line.concept, "amount": line.amount, "evidence": line.evidence}
        lines[line.kind].append(code | values)
    return header | lines


RESPONSE = response_of(CLEAN_EXTRACTION)


def nodes(schema: object) -> Iterator[dict[str, Any]]:
    """Every JSON object inside the schema, the schema itself included."""
    if isinstance(schema, dict):
        yield schema
        schema = list(schema.values())
    if isinstance(schema, list):
        for child in schema:
            yield from nodes(child)


OBJECTS = [node for node in nodes(EXTRACTION_SCHEMA) if node.get("type") == "object"]


def test_the_schema_has_exactly_the_fields_of_the_receipt() -> None:
    assert set(EXTRACTION_SCHEMA["properties"]) == {field.value for field in FieldName}


def test_only_deduction_lines_have_a_sat_code() -> None:
    shapes = sorted(sorted(node["properties"]) for node in OBJECTS if node is not EXTRACTION_SCHEMA)

    assert shapes == [
        ["amount", "concept", "evidence"],
        ["amount", "concept", "evidence", "sat_code"],
        ["evidence", "value"],
    ]


def test_the_schema_stays_within_the_limits_of_the_model() -> None:
    unions = [node for node in nodes(EXTRACTION_SCHEMA) if "anyOf" in node]
    optional = [set(node["properties"]) - set(node["required"]) for node in OBJECTS]

    assert len(unions) == 11
    assert optional == [set()] * 4


def test_no_object_of_the_schema_accepts_other_properties() -> None:
    assert [node["additionalProperties"] for node in OBJECTS] == [False] * 4


def test_the_document_text_sits_inside_the_document_tags() -> None:
    message = user_message(DocumentText("NETO {text} 10,000.00"))

    assert message == "<document>\nNETO {text} 10,000.00\n</document>"


@pytest.mark.parametrize(
    ("part", "changed"),
    [
        ("SYSTEM_PROMPT", "another prompt"),
        ("DOCUMENT_TEMPLATE", "<receipt>{text}</receipt>"),
        ("EXTRACTION_SCHEMA", {"type": "object"}),
    ],
)
def test_the_prompt_hash_covers_everything_that_is_sent(
    part: str, changed: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = prompt_sha256()
    assert prompt_sha256() == before

    monkeypatch.setattr(extraction_schema, part, changed)

    assert prompt_sha256() != before


def test_a_complete_response_keeps_every_value_as_printed() -> None:
    assert parse_response(json.dumps(RESPONSE), META) == CLEAN_EXTRACTION


def test_an_amount_is_kept_as_printed_and_converted_by_code() -> None:
    fragment = "NETO A PAGAR 10,000.00"
    response = RESPONSE | {"net_pay": {"value": "10,000.00", "evidence": fragment}}

    extraction = parse_response(json.dumps(response), META)

    assert isinstance(extraction, RawExtraction)
    assert extraction.header[FieldName.NET_PAY] == RawField("10,000.00", fragment)
    assert normalize(extraction)[0].net_pay.value == Money(1_000_000)


def test_what_is_not_printed_stays_empty() -> None:
    absent: dict[str, Any] = {"total_other_payments": None, "other_payment_lines": []}
    response = RESPONSE | absent

    extraction = parse_response(json.dumps(response), META)

    assert isinstance(extraction, RawExtraction)
    assert set(FieldName) - set(LineKind) - set(extraction.header) == {
        FieldName.TOTAL_OTHER_PAYMENTS
    }
    assert [line.kind for line in extraction.lines] == [
        LineKind.EARNING,
        LineKind.DEDUCTION,
        LineKind.DEDUCTION,
    ]


NET_PAY = RESPONSE["net_pay"]
EARNING = RESPONSE["earning_lines"][0]


@pytest.mark.parametrize(
    "text",
    [
        "",
        f"The receipt says: {SOURCE_TEXT}",
        json.dumps(RESPONSE)[:-1],
        json.dumps([RESPONSE]),
        json.dumps({name: value for name, value in RESPONSE.items() if name != "employee_curp"}),
        json.dumps(RESPONSE | {"net_pay": "10,000.00"}),
        json.dumps(RESPONSE | {"net_pay": NET_PAY | {"value": 10000.0}}),
        json.dumps(RESPONSE | {"net_pay": {"value": "10,000.00"}}),
        json.dumps(RESPONSE | {"earning_lines": [EARNING | {"concept": None}]}),
        json.dumps(RESPONSE | {"earning_lines": None}),
    ],
    ids=[
        "empty",
        "prose",
        "cut",
        "a list",
        "missing field",
        "no evidence object",
        "amount as a number",
        "missing evidence",
        "null in a line",
        "null list",
    ],
)
def test_a_malformed_response_is_rejected_with_a_code_and_no_text(text: str) -> None:
    assert parse_response(text, META) == ExtractionRejected(RejectionCode.MALFORMED, META)


@pytest.mark.parametrize(
    "extra",
    [
        {"approved": True},
        {"net_pay": NET_PAY | {"cents": 1_000_000}},
        {"earning_lines": [EARNING | {"is_loan": False}]},
        {"approved": True, "net_pay": 10000.0},
    ],
    ids=["receipt", "field", "line", "also malformed"],
)
def test_an_extra_field_rejects_the_whole_response(extra: dict[str, Any]) -> None:
    rejected = parse_response(json.dumps(RESPONSE | extra), META)

    assert rejected == ExtractionRejected(RejectionCode.EXTRA_FIELD, META)
