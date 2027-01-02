"""The script of the page against a real server of the demo, on this machine.

Without Node these tests are skipped here and fail in CI (`tests/page.py`).
"""

import re
from pathlib import Path
from time import sleep
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response

from app.api.app import create_app
from app.api.schemas import CalculatedCapacity
from app.api.service import DemoService, RequestRefused, demo_service
from app.labels import ERROR_LABELS
from app.settings import ErrorCode, Mode
from tests.corpus import pdf_with_pages
from tests.page import visit

MB = 1024 * 1024
RFC = "ZUQX850230AB4"  # synthetic
NO_RESPONSE = "No se obtuvo respuesta de la demo. Intenta de nuevo en unos segundos."
SAMPLE = {"click": "nomina-004"}
QUESTION = {"click": "Q01"}
AGAIN = {"click": "another"}


def last_of(app: FastAPI, *steps: dict[str, Any]) -> dict[str, Any]:
    """What the last step shows, which has to be without an error."""
    shown: dict[str, Any] = visit(app, *steps)["seen"][-1]
    assert shown["error"] == ""
    return shown


def result_of(app: FastAPI, *steps: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = last_of(app, *steps)["result"]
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


# The stages.


def test_the_page_opens_with_its_mode_and_the_receipts(public: FastAPI) -> None:
    (shown,) = visit(public)["seen"]

    assert shown["mode"] == "Demo pública con respuestas grabadas"
    assert (shown["stage"], shown["steps"]) == ("elegir", ["actual", "pendiente", "pendiente"])
    assert (shown["error"], shown["result"], shown["answer"]) == ("", None, None)
    assert len(shown["buttons"]) == 6
    assert shown["buttons"][0] == "nomina-004Recibo correcto con un préstamo vigente"


def test_a_receipt_goes_through_the_three_stages_and_back(public: FastAPI) -> None:
    _, result, back = visit(public, SAMPLE, AGAIN)["seen"]

    assert result["stages"] == ["progreso", "resultado"]
    assert (result["stage"], result["steps"]) == ("resultado", ["hecho", "hecho", "actual"])
    assert len(result["buttons"]) == 21  # the 20 questions, and the one that goes back
    assert result["answer"] is None
    assert (back["stage"], back["steps"]) == ("elegir", ["actual", "pendiente", "pendiente"])
    assert (len(back["buttons"]), back["disabled"]) == (6, 0)


def test_the_bar_is_complete_with_the_response_and_the_steps_can_be_read(public: FastAPI) -> None:
    shown = last_of(public, SAMPLE)

    values = [int(step["value"].removesuffix("%")) for step in shown["progress"]]
    assert {step["name"] for step in shown["progress"]} == {"--avance"}
    assert values == sorted(set(values))
    assert (values[0], values[-1], shown["bar"]) == (0, 100, "100")
    assert shown["tasks"] == ["Listo"] * 5
    assert shown["message"] == "Ya casi terminamos…"
    assert shown["duration"] >= 1_500


def test_the_bar_waits_for_a_slow_response(
    public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    analyze = DemoService.analyze_sample

    def slowly(service: DemoService, sample_id: str) -> object:
        sleep(0.8)  # eight seconds for the page, twice what the bar needs to reach its limit
        return analyze(service, sample_id)

    monkeypatch.setattr(DemoService, "analyze_sample", slowly)

    progress = last_of(public, SAMPLE)["progress"]

    waiting = [step["value"] for step in progress if not step["answered"]]
    assert waiting[-1] == "90%"
    assert progress[-1]["value"] == "100%"


# What a receipt shows.


def test_a_clean_receipt_shows_its_values_their_evidence_and_its_capacity(public: FastAPI) -> None:
    result = result_of(public, SAMPLE)

    assert result["title"] == "Resultado de nomina-004"
    assert result["origin"] == "Respuesta grabada"
    assert result["verdict"] == {
        "state": "calculada",
        "lines": [
            "Capacidad de descuento por periodo de pago",
            "$4,771.99",
            "Descuentos por préstamos vigentes: $1,341.45",
            "Tope de descuento: 40.00%",
            "Todas las reglas pasaron",
            "Puedes continuar con la solicitud. Este cálculo no es una aprobación.",
        ],
    }
    assert result["rules"] == [
        {"lines": ["Todos los campos leídos pasaron las reglas.", "Aceptado"], "chip": "ok"}
    ]
    assert len(result["rows"]) == 14
    net_pay = row_of(result, "Neto a pagar")
    assert net_pay["read"] == ["13,942.14", "NETO A PAGAR 13,942.14"]
    assert (net_pay["decision"], net_pay["chip"]) == (["Aceptado"], "ok")
    # Each line of a list has its own fragment.
    assert row_of(result, "Renglones de deducciones")["read"] == [
        "001 SEGURIDAD SOCIAL 361.74",
        "001 SEGURIDAD SOCIAL 361.74",
        "002 ISR 1,115.37",
        "002 ISR 1,115.37",
        "009 PRÉSTAMO DE VIVIENDA 1,341.45",
        "009 PRÉSTAMO DE VIVIENDA 1,341.45",
    ]
    absent = row_of(result, "Total de otros pagos")
    assert absent["read"] == ["Sin valor ni fragmento de origen"]
    assert (absent["decision"], absent["chip"]) == (["No impreso"], "neutro")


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

    _, amount, loans, *_ = result_of(public, SAMPLE)["verdict"]["lines"]

    assert amount == printed
    assert loans == f"Descuentos por préstamos vigentes: {printed}"


def test_a_failed_rule_is_beside_the_value_and_there_is_no_amount(public: FastAPI) -> None:
    result = result_of(public, {"click": "nomina-025"})

    reason = "Percepciones más otros pagos menos deducciones no es igual al neto a pagar."
    net_pay = row_of(result, "Neto a pagar")
    assert net_pay["read"][0] == "18,388.10"
    assert (net_pay["decision"], net_pay["chip"]) == (["A revisión", reason], "revision")
    fields = "Total de percepciones, Total de deducciones, Neto a pagar, Total de otros pagos"
    assert result["rules"] == [{"lines": [reason, fields, "A revisión"], "chip": "revision"}]
    assert result["verdict"] == {
        "state": "revision",
        "lines": [
            "Requiere tu revisión",
            "Capacidad no calculada",
            "Hay campos obligatorios en revisión.",
            f"Campos en revisión: {fields}",
        ],
    }


def test_a_value_without_evidence_says_so(public: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    """The demo has no such receipt, so the fragments are taken from the result."""
    monkeypatch.setattr("app.api.presenters.ReadValue", _without_evidence)

    net_pay = row_of(result_of(public, SAMPLE), "Neto a pagar")

    assert net_pay["read"] == ["13,942.14", "Sin fragmento de origen"]


def _without_evidence(value: str | None, evidence: str | None) -> object:
    from app.api.schemas import ReadValue

    return ReadValue(value=value, evidence=None)


def test_a_reason_of_the_whole_receipt_is_shown(public: FastAPI) -> None:
    result = result_of(public, {"click": "nomina-022"})

    reason = "El recibo es de una nómina extraordinaria."
    assert result["rules"] == [
        {"lines": [reason, "Todo el recibo", "A revisión"], "chip": "revision"}
    ]
    assert result["verdict"]["state"] == "revision"
    assert reason in result["verdict"]["lines"]


def test_a_capacity_of_a_receipt_in_review_does_not_say_that_every_rule_passed(
    local: FastAPI, data_dir: Path, tmp_path: Path
) -> None:
    """An XML that cannot be read sends the receipt to review and keeps its fields."""
    xml = tmp_path / "recibo.xml"
    xml.write_bytes(b"<html>")
    files = {"pdf": str(data_dir / "corpus" / "nomina-004.pdf"), "xml": str(xml)}

    result = result_of(local, {"files": files, "click": "ask-upload"})

    assert result["verdict"]["state"] == "calculada"
    assert "$4,771.99" in result["verdict"]["lines"]
    assert result["verdict"]["lines"][-2:] == [
        "El recibo requiere revisión",
        "Revisa los puntos marcados antes de continuar. Este cálculo no es una aprobación.",
    ]
    assert result["rules"][0]["lines"][0] == "No se pudo leer el XML del recibo."


# What a question shows.


def test_an_answer_shows_its_quotes_beside_their_clauses(public: FastAPI) -> None:
    shown = last_of(public, SAMPLE, QUESTION)

    answer = shown["answer"]
    assert (answer["state"], answer["origin"]) == ("respaldada", "Respuesta grabada")
    assert answer["outcome"] == "Respuesta respaldada por la política"
    assert len(answer["text"]) > 10
    assert len(answer["quotes"]) >= 1
    for clause, quote, text in answer["quotes"]:
        assert re.match(r"Cláusula \d+\. \w+", clause)
        # A quote can differ from its clause in its spaces.
        assert " ".join(quote.split()) in " ".join(text.split())
    assert shown["pressed"] == ["Q01"]
    # The result of the receipt is still there.
    assert (shown["stage"], shown["stages"]) == ("resultado", [])
    assert shown["result"]["title"] == "Resultado de nomina-004"


def test_a_question_that_the_policy_does_not_answer_shows_the_message(public: FastAPI) -> None:
    shown = last_of(public, SAMPLE, QUESTION, {"click": "Q13"})

    assert shown["pressed"] == ["Q13"]
    answer = shown["answer"]
    assert (answer["state"], answer["outcome"]) == ("ausente", "No está en la política")
    assert answer["text"] == "No se encontró la respuesta en la política."
    assert (answer["origin"], answer["quotes"]) == ("Respuesta grabada", [])


def test_an_answer_that_is_withheld_has_its_own_state(
    public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    body: dict[str, object] = {
        "origin": {"label": "Respuesta grabada"},
        "outcome": "withheld",
        "message": "Un mensaje.",
        "answer": None,
        "citations": [],
    }
    monkeypatch.setattr("app.api.app.present_answer", lambda *_: JSONResponse(body))

    answer = last_of(public, SAMPLE, QUESTION)["answer"]

    assert (answer["state"], answer["outcome"]) == ("retenida", "Respuesta no mostrada")
    assert (answer["text"], answer["quotes"]) == ("Un mensaje.", [])


def test_each_result_replaces_the_one_before(public: FastAPI) -> None:
    seen = visit(public, {"click": "nomina-025"}, AGAIN, SAMPLE)["seen"]

    assert [len(seen[position]["result"]["rows"]) for position in (1, 3)] == [14, 14]
    assert seen[1]["result"]["verdict"]["state"] == "revision"
    assert seen[3]["result"]["verdict"]["lines"][1] == "$4,771.99"
    assert "Capacidad no calculada" not in str(seen[3]["result"])
    # The bar starts again.
    assert seen[3]["progress"][0]["value"] == "0%"


# What a local mode sends.


def test_an_uploaded_receipt_shows_its_result(local: FastAPI, data_dir: Path) -> None:
    corpus = data_dir / "corpus"
    files = {"pdf": str(corpus / "nomina-030.pdf"), "xml": str(corpus / "nomina-030.xml")}

    visited = visit(local, {"files": files, "click": "ask-upload"})

    shown = visited["seen"][-1]
    assert shown["stages"] == ["progreso", "resultado"]
    assert shown["result"]["title"] == "Resultado de nomina-030.pdf"
    net_pay = row_of(shown["result"], "Neto a pagar")
    assert "No coincide con el XML del recibo." in net_pay["decision"]
    assert visited["requests"][-1]["parts"] == ["pdf", "xml"]


def test_an_image_shows_that_the_model_was_not_asked(local: FastAPI, tmp_path: Path) -> None:
    image = tmp_path / "recibo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")

    result = result_of(local, {"files": {"pdf": str(image)}, "click": "ask-upload"})

    assert result["origin"] == "No se consultó al modelo"
    reason = "No se pudo abrir el archivo como PDF."
    assert reason in result["verdict"]["lines"]
    assert [rule["lines"][:2] for rule in result["rules"]] == [[reason, "Todo el recibo"]]
    assert row_of(result, "RFC del empleado")["read"] == ["Sin valor ni fragmento de origen"]


def test_each_origin_is_the_one_of_its_result(local: FastAPI, tmp_path: Path) -> None:
    image = tmp_path / "recibo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")
    upload = {"files": {"pdf": str(image)}, "click": "ask-upload"}

    _, first, _, second, asked = visit(local, SAMPLE, AGAIN, upload, QUESTION)["seen"]

    assert first["result"]["origin"] == "Respuesta grabada"
    assert second["result"]["origin"] == "No se consultó al modelo"
    assert asked["result"]["origin"] == "No se consultó al modelo"
    assert asked["answer"]["origin"] == "Respuesta grabada"


def test_a_written_question_shows_its_answer(local: FastAPI) -> None:
    question = "¿Cuál es el tope de descuento?"
    asked = {"set": {"free-text": question}, "click": "ask-free-text"}

    visited = visit(local, SAMPLE, {"click": "Q13"}, asked)

    shown = visited["seen"][-1]
    assert (shown["answer"]["question"], shown["answer"]["state"]) == (question, "respaldada")
    assert shown["pressed"] == []
    assert question not in str(visited["requests"][-1]["path"])


def test_every_request_has_the_header_of_the_page(local: FastAPI, data_dir: Path) -> None:
    pdf = str(data_dir / "corpus" / "nomina-004.pdf")

    requests = visit(
        local,
        SAMPLE,
        QUESTION,
        AGAIN,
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
    assert (shown["error"], shown["stage"], shown["stages"]) == (message, "elegir", [])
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
    asked = {"set": {"free-text": RFC}, "click": "ask-free-text"}

    shown = visit(local, SAMPLE, QUESTION, asked)["seen"][-1]

    assert (shown["error"], shown["answer"]) == (ERROR_LABELS[code], None)
    assert (shown["stage"], shown["disabled"]) == ("resultado", 0)  # another can be made
    assert shown["result"]["title"] == "Resultado de nomina-004"


def test_an_error_of_a_receipt_returns_to_the_first_stage(local: FastAPI, tmp_path: Path) -> None:
    pdf = tmp_path / f"{RFC}.pdf"
    pdf.write_bytes(pdf_with_pages("NETO"))
    upload = {"files": {"pdf": str(pdf)}, "click": "ask-upload"}

    _, failed, after = visit(local, upload, SAMPLE)["seen"]

    assert failed["error"] == ERROR_LABELS[ErrorCode.NO_RECORDING]
    assert (failed["stages"], failed["disabled"]) == (["progreso", "elegir"], 0)
    # It does not say that the steps were done.
    assert "100%" not in [step["value"] for step in failed["progress"]]
    assert (after["error"], after["stage"]) == ("", "resultado")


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

    shown = visit(public, SAMPLE)["seen"][-1]

    assert (shown["error"], shown["stage"]) == (NO_RESPONSE, "elegir")


@pytest.mark.parametrize("body", [{}, None])
def test_a_receipt_that_cannot_be_shown_has_a_message(
    body: object, public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.api.app.present_receipt", lambda *_: JSONResponse(body))

    shown = visit(public, SAMPLE)["seen"][-1]

    assert (shown["error"], shown["stage"], shown["disabled"]) == (NO_RESPONSE, "elegir", 0)


@pytest.mark.parametrize(
    "body",
    [
        {},
        # It fails after the answer is written, because there is no origin to show.
        {"outcome": "answered", "citations": []},
    ],
)
def test_an_answer_that_cannot_be_shown_has_a_message(
    body: object, public: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.api.app.present_answer", lambda *_: JSONResponse(body))

    shown = visit(public, SAMPLE, QUESTION)["seen"][-1]

    assert (shown["error"], shown["answer"], shown["disabled"]) == (NO_RESPONSE, None, 0)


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
@pytest.mark.parametrize("mode", [Mode.PUBLIC, Mode.LOCAL_REPLAY])
def test_without_a_catalog_there_is_a_message_and_a_button_loads_the_page_again(
    mode: Mode,
    answer: Response,
    message: str,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.api.app.present_catalog", lambda *_: answer)

    visited = visit(create_app(demo_service(data_dir), mode), {"click": "retry"})

    assert len(visited["seen"]) == 2
    for shown in visited["seen"]:
        assert (shown["error"], shown["stage"]) == (message, "elegir")
        assert shown["buttons"] == ["Volver a intentar"]
    assert visited["reloads"] == 1


def test_with_a_catalog_there_is_nothing_to_load_again(public: FastAPI) -> None:
    visited = visit(public, SAMPLE)

    assert visited["reloads"] == 0
    assert "Volver a intentar" not in visited["seen"][0]["buttons"]
