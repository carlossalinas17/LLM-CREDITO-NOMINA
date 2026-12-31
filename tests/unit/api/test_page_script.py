"""The script of the page against a real server of the demo, on this machine.

Without Node these tests are skipped here and fail in CI (`tests/page.py`).
"""

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response

from app.api.app import create_app
from app.api.schemas import CalculatedCapacity
from app.api.service import RequestRefused, demo_service
from app.labels import ERROR_LABELS
from app.settings import ErrorCode, Mode
from tests.corpus import pdf_with_pages
from tests.page import visit

MB = 1024 * 1024
RFC = "ZUQX850230AB4"  # synthetic
NO_RESPONSE = "No se obtuvo respuesta de la demo. Intente de nuevo en unos segundos."


def result_of(app: FastAPI, *steps: dict[str, Any]) -> dict[str, Any]:
    """What the last step shows, which has to be a result."""
    shown = visit(app, *steps)["seen"][-1]
    assert shown["error"] == ""
    result: dict[str, Any] = shown["result"]
    return result


def row_of(result: dict[str, Any], name: str) -> dict[str, Any]:
    (row,) = [row for row in result["rows"] if row["name"] == name]
    return dict(row)


@pytest.fixture
def public(data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), Mode.PUBLIC)


@pytest.fixture
def local(data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), Mode.LOCAL_REPLAY)


# The lists, and what they show.


def test_the_page_opens_with_its_mode_and_nothing_to_show(public: FastAPI) -> None:
    (shown,) = visit(public)["seen"]

    assert shown["mode"] == "Demo pública con respuestas grabadas"
    assert (shown["error"], shown["result"], shown["enabled"]) == ("", None, 2)


def test_a_clean_receipt_shows_its_values_their_evidence_and_its_capacity(public: FastAPI) -> None:
    result = result_of(public, {"click": "ask-sample"})

    assert result["title"] == "Recibo correcto con un préstamo vigente"
    assert result["origin"] == "Respuesta grabada"
    assert result["summary"] == ["Todos los campos leídos pasaron las reglas."]
    assert result["capacity"] == {
        "title": "Capacidad de descuento por periodo de pago",
        "amount": "$4,771.99",
        "details": [
            "Descuentos por préstamos vigentes: $1,341.45",
            "Tope de descuento: 40.00%",
        ],
    }
    assert len(result["rows"]) == 14
    net_pay = row_of(result, "Neto a pagar")
    value, evidence = net_pay["read"]
    assert re.fullmatch(r"[\d,]+\.\d\d", value)
    assert evidence.startswith("Fragmento del recibo: ")
    assert value in evidence
    assert net_pay["decision"] == ["Aceptado"]


@pytest.mark.parametrize(
    ("cents", "printed"),
    [
        (0, "$0.00"),
        (5, "$0.05"),
        (99, "$0.99"),
        (100, "$1.00"),
        (99_999, "$999.99"),
        (100_000, "$1,000.00"),
        (280_000, "$2,800.00"),
        (123_456_789, "$1,234,567.89"),
    ],
)
def test_an_amount_is_printed_from_its_cents(
    cents: int, printed: str, public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Zero is a result too, as for a receipt without loans."""
    capacity = CalculatedCapacity(amount_cents=cents, loans_cents=cents, cap_basis_points=4_000)
    monkeypatch.setattr("app.api.presenters._capacity", lambda _: capacity)

    shown = result_of(public, {"click": "ask-sample"})["capacity"]

    assert shown["amount"] == printed
    assert shown["details"][0] == f"Descuentos por préstamos vigentes: {printed}"


def test_a_failed_rule_is_beside_the_value_and_there_is_no_amount(public: FastAPI) -> None:
    result = result_of(public, {"set": {"sample": "nomina-025"}, "click": "ask-sample"})

    net_pay = row_of(result, "Neto a pagar")
    assert net_pay["read"][0] == "18,388.10"
    assert net_pay["decision"] == [
        "En revisión",
        "Percepciones más otros pagos menos deducciones no es igual al neto a pagar.",
    ]
    assert result["summary"] == ["El recibo requiere revisión."]
    assert result["capacity"]["title"] == "Capacidad no calculada"
    assert result["capacity"]["amount"] == ""
    assert result["capacity"]["details"][0] == "Hay campos obligatorios en revisión."
    assert "Neto a pagar" in result["capacity"]["details"]
    assert "$" not in str(result["capacity"])


def test_a_reason_of_the_whole_receipt_is_shown(public: FastAPI) -> None:
    result = result_of(public, {"set": {"sample": "nomina-022"}, "click": "ask-sample"})

    assert "El recibo es de una nómina extraordinaria." in result["summary"]
    assert result["capacity"]["title"] == "Capacidad no calculada"


def test_an_answer_shows_its_quotes_beside_their_clauses(public: FastAPI) -> None:
    result = result_of(public, {"set": {"question": "Q01"}, "click": "ask-question"})

    assert (result["origin"], result["capacity"]) == ("Respuesta grabada", None)
    answer, *citations = result["rows"]
    assert answer["name"] == "Respuesta"
    assert len(answer["read"][0]) > 10
    assert answer["decision"] == ["Respuesta respaldada por la política"]
    assert len(citations) >= 1
    for citation in citations:
        assert re.match(r"Cláusula \d+\. \w+", citation["name"])
        checked, clause = citation["decision"]
        assert checked == "La cita está en la cláusula"
        (quote,) = citation["read"]
        # A quote can differ from its clause in its spaces.
        assert " ".join(quote.split()) in " ".join(clause.split())


def test_a_question_that_the_policy_does_not_answer_shows_the_message(public: FastAPI) -> None:
    result = result_of(public, {"set": {"question": "Q13"}, "click": "ask-question"})

    assert result["rows"] == [
        {
            "name": "Respuesta",
            "read": ["Sin texto para mostrar"],
            "decision": [
                "No está en la política",
                "No se encontró la respuesta en la política.",
            ],
        }
    ]


def test_each_result_replaces_the_one_before(public: FastAPI) -> None:
    seen = visit(
        public,
        {"set": {"sample": "nomina-025"}, "click": "ask-sample"},
        {"set": {"question": "Q01"}, "click": "ask-question"},
        {"set": {"sample": "nomina-004"}, "click": "ask-sample"},
    )["seen"]

    assert [len(shown["result"]["rows"]) == 14 for shown in seen[1:]] == [True, False, True]
    assert seen[-1]["result"]["capacity"]["amount"] == "$4,771.99"
    assert seen[-1]["enabled"] == 2


# What a local mode sends.


def test_an_uploaded_receipt_shows_its_result(local: FastAPI, data_dir: Path) -> None:
    corpus = data_dir / "corpus"
    files = {"pdf": str(corpus / "nomina-030.pdf"), "xml": str(corpus / "nomina-030.xml")}

    visited = visit(local, {"files": files, "click": "ask-upload"})

    result = visited["seen"][-1]["result"]
    assert result["title"] == "nomina-030.pdf"
    assert "No coincide con el XML del recibo." in row_of(result, "Neto a pagar")["decision"]
    assert visited["requests"][-1]["parts"] == ["pdf", "xml"]


def test_an_image_shows_that_the_model_was_not_asked(local: FastAPI, tmp_path: Path) -> None:
    image = tmp_path / "recibo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")

    result = result_of(local, {"files": {"pdf": str(image)}, "click": "ask-upload"})

    assert result["origin"] == "No se consultó al modelo"
    assert "No se pudo abrir el archivo como PDF." in result["summary"]
    assert row_of(result, "RFC del empleado")["read"] == ["Sin texto para mostrar"]


def test_the_origin_is_the_one_of_the_last_result(local: FastAPI, tmp_path: Path) -> None:
    image = tmp_path / "recibo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")

    seen = visit(
        local,
        {"click": "ask-sample"},
        {"files": {"pdf": str(image)}, "click": "ask-upload"},
        {"click": "ask-question"},
    )["seen"]

    assert [shown["result"]["origin"] for shown in seen[1:]] == [
        "Respuesta grabada",
        "No se consultó al modelo",
        "Respuesta grabada",
    ]


def test_a_written_question_shows_its_answer(local: FastAPI) -> None:
    question = "¿Cuál es el tope de descuento?"

    visited = visit(local, {"set": {"free-text": question}, "click": "ask-free-text"})

    result = visited["seen"][-1]["result"]
    assert result["title"] == question
    assert result["rows"][0]["decision"] == ["Respuesta respaldada por la política"]
    assert question not in str(visited["requests"][-1]["path"])


def test_every_request_has_the_header_of_the_page(local: FastAPI, data_dir: Path) -> None:
    pdf = str(data_dir / "corpus" / "nomina-004.pdf")

    requests = visit(
        local,
        {"click": "ask-sample"},
        {"click": "ask-question"},
        {"files": {"pdf": pdf}, "click": "ask-upload"},
        {"set": {"free-text": "¿Cuál es el tope de descuento?"}, "click": "ask-free-text"},
    )["requests"]

    assert [(request["method"], request["path"]) for request in requests] == [
        ("GET", "/api/catalog"),
        ("POST", "/api/samples/nomina-004/analysis"),
        ("POST", "/api/questions/Q01/answer"),
        ("POST", "/api/receipts/analysis"),
        ("POST", "/api/questions/answer"),
    ]
    assert [request["headers"]["X-Requested-With"] for request in requests] == ["nomina-demo"] * 5


# What is refused.


@pytest.mark.parametrize(
    ("pdf_size", "xml_size", "message"),
    [
        (5 * MB + 1, None, "El PDF supera el límite de 5 MB."),
        (100, MB + 1, "El XML supera el límite de 1 MB."),
        (5 * MB + 1, MB + 1, "El PDF supera el límite de 5 MB."),
    ],
    ids=["PDF", "XML", "both"],
)
def test_a_file_over_its_limit_is_refused_before_it_is_sent(
    pdf_size: int, xml_size: int | None, message: str, local: FastAPI, tmp_path: Path
) -> None:
    files = {"pdf": tmp_path / "recibo.pdf"}
    files["pdf"].write_bytes(bytes(pdf_size))
    if xml_size is not None:
        files["xml"] = tmp_path / "recibo.xml"
        files["xml"].write_bytes(bytes(xml_size))

    chosen = {id_: str(path) for id_, path in files.items()}
    visited = visit(local, {"files": chosen, "click": "ask-upload"})

    shown = visited["seen"][-1]
    assert (shown["error"], shown["result"]) == (message, None)
    assert [request["path"] for request in visited["requests"]] == ["/api/catalog"]


def test_the_limits_are_those_that_the_server_gives(
    data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The script has no limit of its own: with others in the catalog, it applies those."""
    monkeypatch.setattr("app.api.presenters.MAX_PDF_BYTES", 10)
    pdf = tmp_path / "recibo.pdf"
    seen = []
    for size in (10, 11):
        pdf.write_bytes(bytes(size))
        app = create_app(demo_service(data_dir), Mode.LOCAL_REPLAY)
        seen.append(visit(app, {"files": {"pdf": str(pdf)}, "click": "ask-upload"}))

    assert [len(visited["requests"]) for visited in seen] == [2, 1]
    assert seen[1]["seen"][-1]["error"] == "El PDF supera el límite de 5 MB."


def test_without_a_file_nothing_is_sent(local: FastAPI) -> None:
    assert len(visit(local, {"click": "ask-upload"})["requests"]) == 1


@pytest.mark.parametrize("code", ErrorCode)
def test_the_message_of_every_error_is_shown_as_it_was_sent(
    code: ErrorCode, local: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise RequestRefused(code)

    monkeypatch.setattr("app.api.service.DemoService.answer_free", refuse)

    shown = visit(
        local, {"click": "ask-sample"}, {"set": {"free-text": RFC}, "click": "ask-free-text"}
    )["seen"][-1]

    assert (shown["error"], shown["result"]) == (ERROR_LABELS[code], None)
    assert shown["enabled"] == 4  # another request can be made


def test_an_error_of_an_uploaded_file_is_shown(local: FastAPI, tmp_path: Path) -> None:
    pdf = tmp_path / f"{RFC}.pdf"
    pdf.write_bytes(pdf_with_pages("NETO"))

    shown = visit(local, {"files": {"pdf": str(pdf)}, "click": "ask-upload"})["seen"][-1]

    assert shown["error"] == ERROR_LABELS[ErrorCode.NO_RECORDING]


@pytest.mark.parametrize(
    "body",
    [
        "{}",
        "null",
        "<html>",
        '{"message": "Too Many Requests"}',
        '{"code": "unknown_sample"}',
        '{"code": "unknown_sample", "message": ""}',
    ],
)
def test_an_answer_that_is_not_of_the_api_has_its_own_message(
    body: str, public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What is between the page and the demo answers without a code, and can do it in English. A
    code without a message has nothing to show."""
    monkeypatch.setattr("app.api.errors.JSONResponse", lambda *_: Response(body, 429))

    monkeypatch.setattr("app.api.service.DEMO_SAMPLES", ())  # so every sample is refused

    shown = visit(public, {"click": "ask-sample"})["seen"][-1]

    assert (shown["error"], shown["result"]) == (NO_RESPONSE, None)


@pytest.mark.parametrize(
    ("first", "then", "presenter", "body"),
    [
        ("ask-question", "ask-sample", "present_receipt", {}),
        ("ask-question", "ask-sample", "present_receipt", None),
        ("ask-sample", "ask-question", "present_answer", {}),
        # It fails after the answer is written, because there is no origin to show.
        ("ask-sample", "ask-question", "present_answer", {"outcome": "answered", "citations": []}),
    ],
)
def test_a_result_that_cannot_be_shown_has_a_message(
    first: str,
    then: str,
    presenter: str,
    body: object,
    public: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(f"app.api.app.{presenter}", lambda *_: JSONResponse(body))

    _, before, shown = visit(public, {"click": first}, {"click": then})["seen"]

    assert before["result"] is not None
    assert (shown["error"], shown["result"], shown["enabled"]) == (NO_RESPONSE, None, 2)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (JSONResponse({}), NO_RESPONSE),
        (JSONResponse({"mode_label": "", "samples": [{"id": "x", "label": "x"}]}), NO_RESPONSE),
        (Response("<html>", 502), NO_RESPONSE),
        (JSONResponse({"code": "internal_error", "message": "Error."}, 500), "Error."),
    ],
    ids=["empty", "half", "proxy", "error"],
)
def test_without_a_catalog_there_is_a_message_and_any_button_loads_the_page_again(
    answer: Response, message: str, public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.api.app.present_catalog", lambda *_: answer)

    visited = visit(public, {"click": "ask-question"})

    assert len(visited["seen"]) == 2
    for shown in visited["seen"]:
        assert (shown["error"], shown["result"], shown["enabled"]) == (message, None, 2)
    assert visited["reloads"] == 1


def test_with_a_catalog_no_button_loads_the_page_again(public: FastAPI) -> None:
    assert visit(public, {"click": "ask-question"})["reloads"] == 0
