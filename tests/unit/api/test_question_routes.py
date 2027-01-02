"""The policy questions over HTTP, answered with the committed recordings."""

import hashlib
import json
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.api.app import create_app
from app.api.service import demo_service
from app.core.policy_answer import AnswerDraft, DraftCitation
from app.core.policy_document import Passage
from app.settings import DATA_DIR, Mode
from tests.answers import record_answer
from tests.web import send

RFC = "ZUQX850230AB4"  # synthetic
URL = "http://127.0.0.1:8000/api/questions/answer"
FROM_THE_PAGE = {"X-Requested-With": "nomina-demo"}
QUESTIONS = json.loads((DATA_DIR / "policy" / "questions.json").read_text(encoding="utf-8"))
CAP = "¿Cuál es el tope de descuento?"
NOT_LISTED = {
    "code": "unknown_item",
    "message": "El elemento solicitado no está en la lista de la demo.",
}
INVALID_REQUEST = {
    "code": "invalid_request",
    "message": "La solicitud no tiene el formato esperado.",
}
NO_RECORDING = {
    "code": "no_recording",
    "message": (
        "No hay una respuesta grabada para este contenido. "
        "Para obtener una nueva se necesita el modo con llamadas reales."
    ),
}
QUESTION_LENGTH = {
    "code": "question_length",
    "message": "La pregunta debe tener entre 1 y 300 caracteres, y no solo espacios.",
}


@pytest.fixture
def public(data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), Mode.PUBLIC)


@pytest.fixture
def local(data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), Mode.LOCAL_REPLAY)


def ask(app: FastAPI, question: str, **headers: str) -> httpx.Response:
    headers = {**FROM_THE_PAGE, **headers}
    return send(app, "POST", URL, json={"question": question}, headers=headers)


def answer_listed(app: FastAPI, question_id: str) -> httpx.Response:
    return send(app, "POST", f"/api/questions/{question_id}/answer")


# The listed questions.


def test_the_catalog_lists_the_frozen_questions_without_what_is_expected(public: FastAPI) -> None:
    listed = send(public, "GET", "/api/catalog").json()["questions"]

    assert len(listed) == 20
    assert listed == [{"id": question["id"], "text": question["text"]} for question in QUESTIONS]


@pytest.mark.parametrize("mode", Mode)
def test_every_listed_question_has_a_recorded_result(mode: Mode, data_dir: Path) -> None:
    app = create_app(demo_service(data_dir), mode)
    listed = send(app, "GET", "/api/catalog").json()["questions"]

    responses = {question["text"]: answer_listed(app, question["id"]) for question in listed}

    assert [response.status_code for response in responses.values()] == [200] * 20
    results = {text: response.json() for text, response in responses.items()}
    recorded = {"code": "recorded", "label": "Respuesta grabada"}
    assert [result["origin"] for result in results.values()] == [recorded] * 20
    for text, result in results.items():
        assert result["question_id"] == hashlib.sha256(text.encode()).hexdigest()
    outcomes = [result["outcome"] for result in results.values()]
    assert (outcomes.count("answered"), outcomes.count("not_in_policy")) == (11, 9)


def test_a_listed_question_has_its_answer_and_the_clause_that_it_cites(public: FastAPI) -> None:
    result = answer_listed(public, "Q01").json()

    assert "40%" in result["answer"]
    (citation,) = result["citations"]
    assert citation["clause_number"] == 8
    assert citation["quote"] in citation["clause_text"]


def test_a_withheld_answer_is_a_result_without_the_rejected_text(
    data_dir: Path, tmp_path: Path
) -> None:
    data = shutil.copytree(data_dir, tmp_path / "data")
    quote = "el tope de descuento es del 95% del neto"
    record_answer(data, CAP, "El tope es del 95%.", DraftCitation("8", quote))
    app = create_app(demo_service(data), Mode.PUBLIC)

    withheld, not_in_policy = answer_listed(app, "Q01"), answer_listed(app, "Q19")

    assert (withheld.status_code, withheld.json()["outcome"]) == (200, "withheld")
    assert withheld.json()["message"] == (
        "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento."
    )
    assert "95%" not in withheld.text
    assert not_in_policy.json()["message"] == "No se encontró la respuesta en la política."


@pytest.mark.parametrize("question_id", [RFC, "Q21", "q01", "T01", "nomina-004"])
def test_an_id_that_is_not_listed_is_refused_and_not_repeated(
    question_id: str, public: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = answer_listed(public, question_id)

    assert (response.status_code, response.json()) == (404, NOT_LISTED)
    assert "POST /api/questions/{question_id}/answer 404" in logs.text
    assert question_id not in logs.text


# A question that the viewer writes.


def test_the_public_demo_refuses_a_question_without_reading_it(
    public: FastAPI, monkeypatch: pytest.MonkeyPatch, logs: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic")

    responses = [
        ask(public, CAP),
        ask(public, f"plazo para {RFC}"),
        send(public, "POST", URL, content=RFC.encode()),
    ]

    assert [response.status_code for response in responses] == [403] * 3
    assert [response.json() for response in responses] == [
        {
            "code": "public_demo",
            "message": (
                "La demo pública no recibe archivos ni preguntas libres. "
                "Elige un elemento de sus listas."
            ),
        }
    ] * 3
    assert RFC not in logs.text


def test_a_recorded_question_gets_the_result_of_the_listed_one(local: FastAPI) -> None:
    response = ask(local, CAP)

    assert response.status_code == 200
    assert response.json() == answer_listed(local, "Q01").json()


@pytest.mark.parametrize("installed", [True, False], ids=["with the model", "without the model"])
def test_a_new_question_has_no_recording(
    installed: bool,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """The model is not asked in replay, so it does not matter if it is there."""

    def load(download: bool = False) -> Any:
        if installed:
            pytest.fail("the embedding model was loaded")
        raise ImportError("No module named 'fastembed'")

    monkeypatch.setattr("app.composition.embedding_model", load)
    app = create_app(demo_service(data_dir), Mode.LOCAL_REPLAY)

    response = ask(app, f"¿Qué plazo tiene {RFC}?")

    assert (response.status_code, response.json()) == (409, NO_RECORDING)
    assert "POST /api/questions/answer 409" in logs.text
    assert RFC not in logs.text
    assert "plazo" not in logs.text


def test_a_question_whose_recording_is_gone_has_no_recording(
    data_dir: Path, tmp_path: Path
) -> None:
    """It still has its vector, so what is missing is the reply."""
    data = shutil.copytree(data_dir, tmp_path / "data")
    (data / "recordings" / "policy-answers.jsonl").write_text("", encoding="utf-8")

    response = ask(create_app(demo_service(data), Mode.LOCAL_REPLAY), CAP)

    assert (response.status_code, response.json()) == (409, NO_RECORDING)


def test_another_failure_is_not_a_missing_recording(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, logs: pytest.LogCaptureFixture
) -> None:
    class FaultyWriter:
        def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft:
            raise ValueError(f"unexpected text of {RFC} in {question}")

    monkeypatch.setattr("app.api.service.replay_answer_writer", lambda *_: FaultyWriter())
    app = create_app(demo_service(data_dir), Mode.LOCAL_REPLAY)

    responses = [ask(app, CAP), answer_listed(app, "Q01")]

    assert [response.status_code for response in responses] == [500] * 2
    assert {response.json()["code"] for response in responses} == {"internal_error"}
    shown = logs.text + "".join(response.text for response in responses)
    assert RFC not in shown
    assert "tope" not in shown


@pytest.mark.parametrize(
    "question",
    [
        pytest.param("a" * 301, id="301 characters"),
        pytest.param("á" * 301, id="301 characters of two bytes"),
        pytest.param("", id="empty"),
        pytest.param(" \n\t\u00a0", id="only spaces"),
        pytest.param("\u200b", id="zero width space"),
        pytest.param("\ufeff", id="byte order mark"),
        pytest.param("\u3164", id="Hangul filler"),
        pytest.param("\x00", id="NUL"),
        pytest.param("\u115f\u1160\uffa0", id="the other Hangul fillers"),
        pytest.param("\u2800", id="blank Braille pattern"),
        pytest.param("\u034f\ufe0f", id="marks without a letter"),
        pytest.param(" \u200b\n\ufeff\x00\u3164 ", id="several of them"),
    ],
)
def test_a_question_over_or_under_the_limit_is_refused_with_the_limit(
    question: str, local: FastAPI
) -> None:
    response = ask(local, question)

    assert (response.status_code, response.json()) == (422, QUESTION_LENGTH)


@pytest.mark.parametrize("question", ["\u200b?\ufeff", "\u31641", "\x00é", "👩\u200d💻"])
def test_a_question_with_something_visible_is_not_empty(question: str, local: FastAPI) -> None:
    assert ask(local, question).json() == NO_RECORDING


def test_300_characters_are_not_too_many(local: FastAPI) -> None:
    """They are characters, not bytes: these have two each."""
    assert ask(local, "á" * 300).json() == NO_RECORDING


@pytest.mark.parametrize(
    "content",
    [
        pytest.param({"json": {"question": [RFC]}}, id="wrong type"),
        pytest.param({"json": {"question": CAP, RFC: RFC}}, id="unknown field"),
        pytest.param({"json": {"text": RFC}}, id="no question"),
        pytest.param({"json": [RFC]}, id="not an object"),
        pytest.param({"data": {"question": RFC}}, id="a form"),
        pytest.param({"content": b'{"question": "\\ud800' + RFC.encode() + b'"}'}, id="surrogate"),
        pytest.param({"content": f'{{"question": "{RFC}'.encode()}, id="malformed JSON"),
        pytest.param({}, id="nothing"),
    ],
)
def test_an_invalid_question_does_not_get_back_what_it_sent(
    content: dict[str, Any], local: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    headers = dict(FROM_THE_PAGE)
    if "content" in content:
        headers["Content-Type"] = "application/json"

    response = send(local, "POST", URL, headers=headers, **content)

    assert (response.status_code, response.json()) == (422, INVALID_REQUEST)
    assert "POST /api/questions/answer 422" in logs.text
    assert RFC not in f"{response.headers} {logs.text}"


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/api/questions/answer", 405),
        ("POST", "/api/questions/answer", 422),
        ("GET", "/api/questions/Q01/answer", 405),
    ],
)
def test_a_question_in_the_url_is_refused_and_not_logged(
    method: str, path: str, status: int, local: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    url = f"http://127.0.0.1:8000{path}"

    response = send(local, method, url, params={"question": f"{CAP} {RFC}"}, headers=FROM_THE_PAGE)

    assert response.status_code == status
    assert set(response.json()) == {"code", "message"}
    shown = f"{response.text} {response.headers} {logs.text}"
    assert f"{method} /api/questions/" in logs.text  # the request has its line
    assert RFC not in shown
    assert "tope" not in shown


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({"Host": "demo.example"}, id="another site"),
        pytest.param({"X-Requested-With": ""}, id="without the header of the page"),
    ],
)
def test_a_question_of_another_site_is_refused(headers: dict[str, str], local: FastAPI) -> None:
    response = ask(local, CAP, **headers)

    assert (response.status_code, response.json()["code"]) == (403, "forbidden_request")


def test_a_question_larger_than_the_cap_of_the_body_is_refused(local: FastAPI) -> None:
    response = ask(local, "a" * 16 * 1024)

    assert (response.status_code, response.json()["code"]) == (413, "too_large")
