"""The live mode over HTTP, with a provider and an embedding model that are not real.

Each test has its own copy of the data, so the committed ledger is never written.
"""

import asyncio
import hashlib
import json
import shutil
import tempfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.api.app import create_app
from app.api.service import demo_service
from app.composition import approve, load_policy, spend_guard
from app.infrastructure.answer_schema import SYSTEM_PROMPT as ANSWER_PROMPT
from app.infrastructure.local_embedder import EmbeddingModel
from app.settings import DATA_DIR, EMBEDDING_DIMENSIONS, Mode, Provider
from eval.corpus.pdf_layouts import render_layout_a
from tests.corpus import PRINTED, extraction_of, pdf_with_pages
from tests.fakes import StubEmbeddingModel, StubMessagesClient, text_block
from tests.ledger import write_ledger
from tests.receipts import response_of
from tests.web import client_of, send

RFC = "ZUQX850230AB4"  # synthetic
SITE = "http://127.0.0.1:8000"
FROM_THE_PAGE = {"X-Requested-With": "nomina-demo"}
APPROVAL = approve(Provider.ANTHROPIC, True, "", {"NOMINA_ALLOW_SPEND": "1"})
RECORDED = "¿Cuál es el tope de descuento?"  # its reply and its vector are committed
NEW = f"¿Qué tope de descuento se aplica a {RFC}?"
RECEIPT = render_layout_a(PRINTED)  # 12,000.00 before a loan of 2,000.00; it was never recorded
QUOTE = " ".join(load_policy(DATA_DIR)[7].text.split()[:6])
ANSWER = "Hay un tope de descuento."
MESSAGES = {
    "question_too_long_for_model": (
        "La pregunta es demasiado larga para el modelo de búsqueda, que lee menos de 128 tokens "
        "(fragmentos de palabra). Use menos palabras."
    ),
    "input_too_long": (
        "El texto es demasiado largo para una llamada real: se estima que supera el límite de "
        "100,000 tokens (fragmentos de palabra). No se hizo la llamada."
    ),
    "call_cap_reached": (
        "Se alcanzó el número máximo de llamadas reales de la demo. No se hizo la llamada."
    ),
    "budget_reached": (
        "El presupuesto que queda no cubre otra llamada real. No se hizo la llamada."
    ),
    "embedding_model_missing": (
        "El modelo de búsqueda no está instalado en este equipo o no se pudo ejecutar. "
        "No se hizo la llamada."
    ),
    "live_call_failed": (
        "La llamada real al modelo falló o no hubo respuesta. Es posible que se haya cobrado."
    ),
}


class StubProvider(StubMessagesClient):
    """Answers a receipt and a question, each with its own reply."""

    def create(self, **request: Any) -> SimpleNamespace:
        response = super().create(**request)
        reply = response_of(extraction_of(PRINTED))
        if request["system"] == ANSWER_PROMPT:
            reply = {"answer": ANSWER, "citations": [{"passage_id": "8", "quote": QUOTE}]}
        return SimpleNamespace(
            content=[text_block(json.dumps(reply))],
            stop_reason=response.stop_reason,
            usage=response.usage,
        )


class StubLocalModel(StubEmbeddingModel):
    """Its vectors have the length of the committed ones."""

    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        for vector in super().embed(documents):
            yield [*vector, *[0.0] * (EMBEDDING_DIMENSIONS - len(vector))]


@pytest.fixture
def data(data_dir: Path, tmp_path: Path) -> Path:
    return shutil.copytree(data_dir, tmp_path / "data")


@pytest.fixture
def provider() -> StubProvider:
    return StubProvider()


@pytest.fixture
def model() -> StubLocalModel:
    return StubLocalModel()


@pytest.fixture
def app(
    data: Path, provider: StubProvider, model: StubLocalModel, monkeypatch: pytest.MonkeyPatch
) -> FastAPI:
    monkeypatch.setattr("app.composition.anthropic_client", lambda: provider)
    monkeypatch.setattr("app.composition.embedding_model", lambda download=False: model)
    return create_app(demo_service(data, APPROVAL), Mode.LOCAL_LIVE)


def ask(app: FastAPI, question: str = NEW) -> httpx.Response:
    url = f"{SITE}/api/questions/answer"
    return send(app, "POST", url, json={"question": question}, headers=FROM_THE_PAGE)


def upload(app: FastAPI, pdf: bytes = RECEIPT) -> httpx.Response:
    files = {"pdf": (f"{RFC}.pdf", pdf, "application/pdf")}
    return send(app, "POST", f"{SITE}/api/receipts/analysis", files=files, headers=FROM_THE_PAGE)


ASKED = pytest.mark.parametrize("request_to", [ask, upload], ids=["question", "receipt"])


def ledger_of(data: Path) -> Path:
    return data / "recordings" / "spend-ledger.json"


def calls_of(data: Path) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = json.loads(ledger_of(data).read_bytes())["calls"]
    return calls


def assert_error(response: httpx.Response, status: int, code: str) -> None:
    """An error is never one of the outcomes, and it has no part of a result."""
    assert response.status_code == status
    assert response.json() == {"code": code, "message": MESSAGES[code]}


def contents_of(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*")
        if path.is_file()
    }


# What is answered live.


def test_an_uploaded_receipt_is_answered_live(
    app: FastAPI, provider: StubProvider, data: Path
) -> None:
    response = upload(app)

    assert response.status_code == 200
    result = response.json()
    assert result["origin"] == {"code": "live", "label": "Respuesta en vivo"}
    assert (result["status"], result["capacity"]["amount_cents"]) == ("accepted", 280_000)
    assert len(provider.requests) == 1
    assert (len(calls_of(data)), calls_of(data)[-1]["settled"]) == (62, True)


@pytest.mark.parametrize("question", [NEW, RECORDED], ids=["new", "recorded before"])
def test_a_question_that_the_viewer_writes_is_answered_live(
    question: str, app: FastAPI, provider: StubProvider, data: Path, logs: pytest.LogCaptureFixture
) -> None:
    response = ask(app, question)

    assert response.status_code == 200
    result = response.json()
    assert result["origin"] == {"code": "live", "label": "Respuesta en vivo"}
    assert (result["outcome"], result["answer"]) == ("answered", ANSWER)
    (citation,) = result["citations"]
    assert (citation["clause_number"], citation["quote"]) == (8, QUOTE)
    assert citation["quote"] in citation["clause_text"]
    (request,) = provider.requests
    assert question in str(request["messages"])
    assert (len(calls_of(data)), calls_of(data)[-1]["settled"]) == (62, True)
    assert "POST /api/questions/answer 200" in logs.text
    assert RFC not in logs.text
    assert "tope" not in logs.text


@pytest.mark.parametrize(
    "question",
    [
        pytest.param(f"  \t{NEW} \n", id="spaces around it"),
        pytest.param(f"\ufeff{NEW}\u200b", id="invisible characters around it"),
        pytest.param("¿Cua\u0301l  es\r\nel tope?", id="nothing normalized"),
    ],
)
def test_a_question_is_sent_exactly_as_it_was_written(
    question: str, app: FastAPI, provider: StubProvider, model: StubLocalModel
) -> None:
    assert ask(app, question).status_code == 200

    (request,) = provider.requests
    (message,) = request["messages"]
    _, sent = message["content"].split("</passages>\n<question>\n")
    assert sent.removesuffix("\n</question>").encode() == question.encode()
    assert [text.encode() for text in model.texts] == [question.encode()]


def test_what_is_listed_stays_recorded(
    app: FastAPI, provider: StubProvider, model: StubLocalModel, data: Path
) -> None:
    before = contents_of(data)
    catalog = send(app, "GET", "/api/catalog").json()
    paths = [f"/api/samples/{sample['id']}/analysis" for sample in catalog["samples"]]
    paths += [f"/api/questions/{question['id']}/answer" for question in catalog["questions"]]

    results = [send(app, "POST", path).json() for path in paths]

    assert [result["origin"]["code"] for result in results] == ["recorded"] * 26
    assert (provider.requests, model.texts) == ([], [])
    assert contents_of(data) == before


# What is refused, or answered, before a call.


def test_an_image_is_in_review_without_a_call(
    app: FastAPI, provider: StubProvider, data: Path
) -> None:
    before = contents_of(data)

    result = upload(app, b"\x89PNG\r\n\x1a\n" + bytes(1024 * 1024 - 8)).json()

    assert result["origin"] == {"code": "not_called", "label": "No se consultó al modelo"}
    assert [reason["code"] for reason in result["receipt_reasons"]] == ["unreadable_document"]
    assert provider.requests == []
    assert contents_of(data) == before


@pytest.mark.parametrize(
    ("request_to", "content", "code"),
    [
        pytest.param(ask, "a" * 301, "question_length", id="301 characters"),
        pytest.param(ask, "   ", "question_length", id="only spaces"),
        pytest.param(ask, "\u200b\ufeff\u3164\x00", "question_length", id="nothing visible"),
        pytest.param(upload, bytes(5 * 1024 * 1024 + 1), "pdf_too_large", id="PDF size"),
        pytest.param(upload, pdf_with_pages(*["NETO"] * 6), "too_many_pages", id="PDF pages"),
    ],
)
def test_what_is_over_a_limit_makes_no_call(
    request_to: Callable[[FastAPI, Any], httpx.Response],
    content: str | bytes,
    code: str,
    app: FastAPI,
    provider: StubProvider,
    model: StubLocalModel,
    data: Path,
) -> None:
    before = contents_of(data)

    response = request_to(app, content)

    assert response.json()["code"] == code
    assert 400 <= response.status_code < 500
    assert (provider.requests, model.texts) == ([], [])
    assert contents_of(data) == before


def test_a_question_too_long_for_the_embedding_model_makes_no_call(
    app: FastAPI, provider: StubProvider, data: Path
) -> None:
    """The stub counts words as tokens. The question is within 300 characters."""
    longest, too_long = "a " * 127, "a " * 128
    before = contents_of(data)
    assert len(too_long) < 300

    assert_error(ask(app, too_long), 422, "question_too_long_for_model")

    assert provider.requests == []
    assert contents_of(data) == before
    assert ask(app, longest).status_code == 200


def test_a_small_pdf_with_too_much_text_makes_no_call(
    app: FastAPI, provider: StubProvider, data: Path, logs: pytest.LogCaptureFixture
) -> None:
    """Its bytes and its pages are within their limits: only its text is not."""
    pdf = pdf_with_pages(*["NETO " * 4_000] * 5)
    before = contents_of(data)
    assert len(pdf) < 4_000

    assert_error(upload(app, pdf), 422, "input_too_long")

    assert provider.requests == []
    assert contents_of(data) == before
    assert "failed: InputTooLong" in logs.text


@ASKED
def test_the_limit_of_the_text_covers_receipts_and_questions(
    request_to: Callable[[FastAPI], httpx.Response],
    app: FastAPI,
    provider: StubProvider,
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No question can reach the real limit, so the limit is lowered here."""
    monkeypatch.setattr("app.composition.MAX_PRICED_INPUT_TOKENS", 2_000)
    limited = create_app(demo_service(data, APPROVAL), Mode.LOCAL_LIVE)
    before = contents_of(data)

    assert_error(request_to(limited), 422, "input_too_long")

    assert provider.requests == []
    assert contents_of(data) == before
    assert request_to(app).status_code == 200


# When the call is not possible, or fails.


@ASKED
def test_a_provider_that_does_not_respond_is_an_error(
    request_to: Callable[[FastAPI], httpx.Response],
    app: FastAPI,
    provider: StubProvider,
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    def time_out(**request: Any) -> None:
        raise TimeoutError(f"no response to {request}")

    monkeypatch.setattr(provider, "create", time_out)

    assert_error(request_to(app), 502, "live_call_failed")

    call = calls_of(data)[-1]
    assert (len(calls_of(data)), call["settled"], call["output_tokens"]) == (62, False, 16_000)
    assert call["cost_micro_usd"] > 8_000  # the price of those output tokens alone
    assert "failed: TimeoutError" in logs.text
    assert "unexpected error" not in logs.text
    assert RFC not in logs.text
    assert "no response" not in logs.text


def test_a_failed_call_is_not_replaced_by_the_recorded_reply(
    app: FastAPI, provider: StubProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "create", lambda **request: 1 / 0)

    assert_error(ask(app, RECORDED), 502, "live_call_failed")


@ASKED
def test_a_paid_reply_is_lost_when_the_ledger_cannot_be_written(
    request_to: Callable[[FastAPI], httpx.Response],
    app: FastAPI,
    provider: StubProvider,
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    """Another process holds the file. The call was paid, so its worst case stays."""
    answer = provider.create

    def answer_while_the_ledger_is_held(**request: Any) -> SimpleNamespace:
        def refuse(path: Path, text: str) -> None:
            raise PermissionError(f"{path} is in use")

        monkeypatch.setattr("app.infrastructure.spend_guard.replace_text", refuse)
        return answer(**request)

    monkeypatch.setattr(provider, "create", answer_while_the_ledger_is_held)

    assert_error(request_to(app), 502, "live_call_failed")

    assert len(provider.requests) == 1
    call = calls_of(data)[-1]
    assert (len(calls_of(data)), call["settled"], call["output_tokens"]) == (62, False, 16_000)
    assert "failed: PermissionError" in logs.text
    assert "unexpected error" not in logs.text
    assert "is in use" not in logs.text


@ASKED
def test_a_paid_reply_is_lost_when_the_ledger_is_damaged_during_the_call(
    request_to: Callable[[FastAPI], httpx.Response],
    app: FastAPI,
    provider: StubProvider,
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    answer = provider.create

    def answer_and_damage(**request: Any) -> SimpleNamespace:
        ledger_of(data).write_text(f'{{"calls": "{RFC}"', encoding="utf-8")
        return answer(**request)

    monkeypatch.setattr(provider, "create", answer_and_damage)

    assert_error(request_to(app), 502, "live_call_failed")
    assert_error(request_to(app), 502, "live_call_failed")

    assert len(provider.requests) == 1  # a damaged ledger stops the next call
    assert "failed: ValidationError" in logs.text
    assert "unexpected error" not in logs.text
    assert RFC not in logs.text


def test_a_question_without_the_embedding_model_makes_no_call(
    app: FastAPI, provider: StubProvider, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def load(download: bool = False) -> EmbeddingModel:
        raise ImportError("No module named 'fastembed'")

    monkeypatch.setattr("app.composition.embedding_model", load)
    before = contents_of(data)

    assert_error(ask(app), 503, "embedding_model_missing")

    assert provider.requests == []
    assert contents_of(data) == before


# The cap and the budget.


@ASKED
def test_no_call_is_made_when_the_cap_is_reached_with_money_left(
    request_to: Callable[[FastAPI], httpx.Response],
    app: FastAPI,
    provider: StubProvider,
    data: Path,
) -> None:
    write_ledger(ledger_of(data), settled=91)
    before = contents_of(data)

    assert_error(request_to(app), 429, "call_cap_reached")

    assert provider.requests == []
    assert len(calls_of(data)) == 91
    assert contents_of(data) == before


@ASKED
def test_no_call_is_made_when_the_budget_is_reached_with_calls_left(
    request_to: Callable[[FastAPI], httpx.Response],
    app: FastAPI,
    provider: StubProvider,
    data: Path,
) -> None:
    calls = calls_of(data)
    calls[0]["cost_micro_usd"] = 5_000_000
    ledger_of(data).write_text(json.dumps({"calls": calls}), encoding="utf-8")
    before = contents_of(data)

    assert_error(request_to(app), 429, "budget_reached")

    assert provider.requests == []
    assert contents_of(data) == before


def test_two_requests_for_the_last_call_make_one(
    app: FastAPI,
    provider: StubProvider,
    model: StubLocalModel,
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each one waits for the other just before its call. The limit only stops a broken test."""
    write_ledger(ledger_of(data), settled=90)
    both, embed = Barrier(2, timeout=10), model.embed

    def embed_together(documents: Sequence[str]) -> list[Sequence[float]]:
        both.wait()
        return list(embed(documents))

    monkeypatch.setattr(model, "embed", embed_together)

    async def ask_at_once() -> list[httpx.Response]:
        async with client_of(app) as client:
            url = f"{SITE}/api/questions/answer"
            asked = [
                client.post(url, json={"question": question}, headers=FROM_THE_PAGE)
                for question in (NEW, "¿Hay un tope?")
            ]
            return await asyncio.gather(*asked)

    responses = asyncio.run(ask_at_once())

    answered, refused = sorted(responses, key=lambda response: response.status_code)
    assert answered.json()["origin"]["code"] == "live"
    assert_error(refused, 429, "call_cap_reached")
    assert len(provider.requests) == 1
    assert (len(calls_of(data)), calls_of(data)[-1]["settled"]) == (91, True)


def test_a_call_that_a_command_adds_after_the_start_counts(
    app: FastAPI, provider: StubProvider, data: Path
) -> None:
    write_ledger(ledger_of(data), settled=89)
    command = spend_guard(data, APPROVAL)
    command.settle(command.reserve("claude-haiku-5-5", 100, 10), 77, 7)

    assert ask(app).status_code == 200
    assert_error(ask(app), 429, "call_cap_reached")

    assert [call["input_tokens"] for call in calls_of(data)[89:]] == [77, 900]
    assert len(provider.requests) == 1


# What stays after the response.


def test_live_calls_change_only_the_ledger(
    app: FastAPI,
    provider: StubProvider,
    data: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    ledger = "recordings/spend-ledger.json"
    before, published = contents_of(data), contents_of(DATA_DIR)
    calls = calls_of(data)

    assert [upload(app).status_code, ask(app).status_code] == [200, 200]

    after = contents_of(data)
    assert {name for name in after.keys() | before if after.get(name) != before.get(name)} == {
        ledger
    }
    assert "recordings/policy-answers.jsonl" in before
    assert calls_of(data)[:-2] == calls
    assert [call["settled"] for call in calls_of(data)[-2:]] == [True, True]
    assert len(provider.requests) == 2
    assert list(temporary.iterdir()) == []
    assert contents_of(DATA_DIR) == published
