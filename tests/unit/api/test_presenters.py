"""What the viewer gets for a receipt: what the LLM read beside what the rules decided.

Every analysis is real, over a PDF rendered in memory. Only the reply of the model is fake. The
results are compared as the JSON that is sent.
"""

from dataclasses import replace
from typing import Any

import pytest

from app.api.presenters import present_receipt
from app.composition import receipt_analysis
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import FieldName, LineKind, RawExtraction, RawField, ReferenceUnreadable
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.settings import Origin
from eval.corpus.cases import SEED, CorpusReceipt, corpus_receipts
from eval.corpus.cfdi_writer import write_cfdi
from eval.corpus.pdf_layouts import render_layout_a
from tests.corpus import extraction_of
from tests.fakes import FakeExtractor
from tests.receipts import CLEAN_EXTRACTION

RECEIPTS = {receipt.id: receipt for receipt in corpus_receipts(SEED)}
CLEAN_WITH_LOAN = RECEIPTS["nomina-004"]
EXTRAORDINARY = RECEIPTS["nomina-022"]
ALTERED_NET_PAY = RECEIPTS["nomina-025"]
DIFFERS_FROM_XML = RECEIPTS["nomina-030"]

NET_PAY_MISMATCH = {
    "code": "net_pay_mismatch",
    "message": "Percepciones más otros pagos menos deducciones no es igual al neto a pagar.",
}
REFERENCE_MISMATCH = {
    "code": "reference_mismatch",
    "message": "No coincide con el XML del recibo.",
}
REQUIRED_FIELD_IN_REVIEW = {
    "code": "required_field_in_review",
    "message": "Hay campos obligatorios en revisión.",
}


def result_of(
    receipt: CorpusReceipt, extraction: RawExtraction | None = None, *, with_xml: bool = False
) -> dict[str, Any]:
    """Analyze the receipt with that extraction, or with one that has no errors."""
    use_case = receipt_analysis(FakeExtractor(extraction or extraction_of(receipt.printed)))
    reference = read_cfdi(write_cfdi(receipt.source)) if with_xml else None
    analysis = use_case.execute(render_layout_a(receipt.printed), reference)
    return present_receipt(analysis, Origin.RECORDED).model_dump(mode="json")


def fields_of(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    fields = {field["name"]: field for field in result["fields"]}
    assert list(fields) == [name.value for name in FieldName]
    return fields


def in_review(result: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    return {
        name: field["decision"]["reasons"]
        for name, field in fields_of(result).items()
        if field["decision"]["status"] == "in_review"
    }


def test_a_clean_receipt_has_the_evidence_of_every_printed_field_and_accepts_it() -> None:
    extraction = extraction_of(CLEAN_WITH_LOAN.printed)
    printed = {name: raw for name, raw in extraction.header.items() if raw.value is not None}

    result = result_of(CLEAN_WITH_LOAN)

    fields = fields_of(result)
    assert len(printed) == 10
    for name, raw in printed.items():
        assert fields[name]["read"] == {"value": raw.value, "evidence": raw.value}
        assert fields[name]["decision"] == {"status": "accepted", "reasons": []}
    assert fields["net_pay"]["label"] == "Neto a pagar"
    assert fields["net_pay"]["read"]["value"] == "13,942.14"
    assert (result["status"], result["receipt_reasons"]) == ("accepted", [])


def test_a_clean_receipt_has_its_lines_as_they_were_read() -> None:
    fields = fields_of(result_of(CLEAN_WITH_LOAN))

    assert [line["concept"] for line in fields["earning_lines"]["lines"]] == [
        "SUELDO",
        "PREMIO DE PUNTUALIDAD",
        "COMISIONES",
    ]
    assert fields["deduction_lines"]["lines"][-1] == {
        "sat_code": "009",
        "concept": "PRÉSTAMO DE VIVIENDA",
        "amount": "1,341.45",
        "evidence": "009 PRÉSTAMO DE VIVIENDA 1,341.45",
    }
    assert fields["deduction_lines"]["decision"] == {"status": "accepted", "reasons": []}


def test_the_capacity_of_a_clean_receipt_is_in_integer_cents() -> None:
    capacity = result_of(CLEAN_WITH_LOAN)["capacity"]

    # 40% of 15,283.59, which is the net pay with the loan added, minus the loan.
    assert capacity == {
        "status": "calculated",
        "amount_cents": 477_199,
        "loans_cents": 134_145,
        "cap_basis_points": 4_000,
    }
    assert type(capacity["amount_cents"]) is int


def test_an_altered_net_pay_is_shown_as_read_with_the_rule_that_failed() -> None:
    result = result_of(ALTERED_NET_PAY)

    net_pay = fields_of(result)["net_pay"]
    assert net_pay["read"] == {"value": "18,388.10", "evidence": "18,388.10"}
    assert net_pay["decision"] == {"status": "in_review", "reasons": [NET_PAY_MISMATCH]}
    assert (result["status"], result["receipt_reasons"]) == ("needs_review", [])


def test_a_withheld_capacity_says_why_and_has_no_amount() -> None:
    capacity = result_of(ALTERED_NET_PAY)["capacity"]

    assert capacity == {
        "status": "withheld",
        "reasons": [REQUIRED_FIELD_IN_REVIEW],
        "fields": [
            {"name": "total_earnings", "label": "Total de percepciones"},
            {"name": "total_deductions", "label": "Total de deducciones"},
            {"name": "net_pay", "label": "Neto a pagar"},
            {"name": "total_other_payments", "label": "Total de otros pagos"},
        ],
    }


def test_a_receipt_that_adds_up_is_in_review_only_because_of_its_xml() -> None:
    alone = result_of(DIFFERS_FROM_XML)
    compared = result_of(DIFFERS_FROM_XML, with_xml=True)

    assert (in_review(alone), alone["capacity"]["status"]) == ({}, "calculated")
    assert in_review(compared) == {
        "total_earnings": [REFERENCE_MISMATCH],
        "net_pay": [REFERENCE_MISMATCH],
        "earning_lines": [REFERENCE_MISMATCH],
    }
    assert compared["capacity"]["status"] == "withheld"


def test_a_value_without_evidence_is_never_accepted() -> None:
    extraction = extraction_of(CLEAN_WITH_LOAN.printed)
    header = {**extraction.header, FieldName.NET_PAY: RawField("13,942.14", evidence=None)}

    result = result_of(CLEAN_WITH_LOAN, replace(extraction, header=header))

    assert fields_of(result)["net_pay"]["read"] == {"value": "13,942.14", "evidence": None}
    assert in_review(result) == {
        "net_pay": [
            {
                "code": "missing_evidence",
                "message": "Falta el fragmento del recibo que respalda el valor.",
            }
        ]
    }
    assert result["capacity"]["status"] == "withheld"


def test_an_optional_field_that_is_not_printed_is_absent_and_not_accepted() -> None:
    fields = fields_of(result_of(CLEAN_WITH_LOAN))

    absent = {"status": "absent", "reasons": []}
    assert fields["total_other_payments"]["read"] == {"value": None, "evidence": None}
    assert fields["total_other_payments"]["decision"] == absent
    assert fields["other_payment_lines"]["lines"] == []
    assert fields["other_payment_lines"]["decision"] == absent


def test_a_blank_value_is_shown_as_read_and_counts_as_not_printed() -> None:
    extraction = extraction_of(CLEAN_WITH_LOAN.printed)
    header = {**extraction.header, FieldName.TOTAL_OTHER_PAYMENTS: RawField(" ", evidence=" ")}

    field = fields_of(result_of(CLEAN_WITH_LOAN, replace(extraction, header=header)))[
        "total_other_payments"
    ]

    assert (field["read"]["value"], field["decision"]["status"]) == (" ", "absent")


def test_an_extraordinary_payroll_keeps_its_fields_and_has_no_capacity() -> None:
    result = result_of(EXTRAORDINARY)

    assert in_review(result) == {}
    assert result["status"] == "needs_review"
    assert result["receipt_reasons"] == [
        {
            "code": "extraordinary_payroll",
            "message": "El recibo es de una nómina extraordinaria.",
        }
    ]
    assert result["capacity"] == {
        "status": "withheld",
        "reasons": [
            {
                "code": "extraordinary_payroll",
                "message": "Una nómina extraordinaria no refleja el ingreso regular del empleado.",
            }
        ],
        "fields": [],
    }


@pytest.mark.parametrize("answered_by", [Origin.RECORDED, Origin.LIVE])
def test_a_document_that_cannot_be_read_says_that_the_model_was_not_called(
    answered_by: Origin,
) -> None:
    analysis = receipt_analysis(FakeExtractor(None)).execute(b"not a PDF")

    result = present_receipt(analysis, answered_by).model_dump(mode="json")

    unreadable = {"code": "unreadable_document", "message": "No se pudo abrir el archivo como PDF."}
    assert result["origin"] == {"code": "not_called", "label": "No se consultó al modelo"}
    assert result["model"] is None
    assert result["receipt_reasons"] == [unreadable]
    assert in_review(result) == {name.value: [unreadable] for name in FieldName}
    assert fields_of(result)["net_pay"]["read"] == {"value": None, "evidence": None}
    assert result["capacity"]["status"] == "withheld"


@pytest.mark.parametrize(
    ("answered_by", "label"),
    [(Origin.RECORDED, "Respuesta grabada"), (Origin.LIVE, "Respuesta en vivo")],
)
def test_a_result_says_where_the_reply_of_the_model_came_from(
    answered_by: Origin, label: str
) -> None:
    analysis = receipt_analysis(FakeExtractor(extraction_of(CLEAN_WITH_LOAN.printed))).execute(
        render_layout_a(CLEAN_WITH_LOAN.printed)
    )

    result = present_receipt(analysis, answered_by).model_dump(mode="json")

    assert result["origin"] == {"code": answered_by.value, "label": label}
    assert result["document_id"] == analysis.document_id
    assert result["model"] == {
        "model_id": "model",
        "prompt_version": "v1",
        "input_tokens": 900,
        "output_tokens": 300,
        "latency_ms": 1_200,
    }


def test_a_rejected_reply_was_a_call_and_leaves_every_field_in_review() -> None:
    rejected = ExtractionRejected(RejectionCode.MALFORMED, CLEAN_EXTRACTION.meta)
    analysis = receipt_analysis(FakeExtractor(rejected)).execute(
        render_layout_a(CLEAN_WITH_LOAN.printed)
    )

    result = present_receipt(analysis, Origin.LIVE).model_dump(mode="json")

    assert result["origin"]["code"] == "live"
    assert result["model"]["model_id"] == "model"
    assert [reason["code"] for reason in result["receipt_reasons"]] == ["extraction_rejected"]
    assert set(in_review(result)) == {name.value for name in FieldName}


def test_an_xml_that_cannot_be_read_is_a_reason_of_the_receipt_and_not_of_a_field() -> None:
    analysis = receipt_analysis(FakeExtractor(extraction_of(CLEAN_WITH_LOAN.printed))).execute(
        render_layout_a(CLEAN_WITH_LOAN.printed), ReferenceUnreadable()
    )

    result = present_receipt(analysis, Origin.RECORDED).model_dump(mode="json")

    assert [reason["code"] for reason in result["receipt_reasons"]] == ["reference_unreadable"]
    assert in_review(result) == {}
    assert result["status"] == "needs_review"


def test_a_reason_shared_by_several_lines_is_given_once() -> None:
    extraction = extraction_of(CLEAN_WITH_LOAN.printed)
    lines = tuple(
        replace(line, evidence=None) if line.kind is LineKind.DEDUCTION else line
        for line in extraction.lines
    )

    reasons = in_review(result_of(CLEAN_WITH_LOAN, replace(extraction, lines=lines)))

    assert [reason["code"] for reason in reasons["deduction_lines"]] == ["missing_evidence"]


def test_the_two_reasons_of_a_field_are_both_given() -> None:
    receipt = replace(
        ALTERED_NET_PAY,
        printed=replace(
            ALTERED_NET_PAY.printed, total_earnings=ALTERED_NET_PAY.source.earnings[0].cents
        ),
    )

    reasons = in_review(result_of(receipt))["total_earnings"]

    assert {reason["code"] for reason in reasons} == {"net_pay_mismatch", "line_totals_mismatch"}
