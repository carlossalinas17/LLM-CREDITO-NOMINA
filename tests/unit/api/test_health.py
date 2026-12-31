"""The health check says that this package can answer everything it lists, and which one it is."""

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.api.app import create_app
from app.api.config import package_commit
from app.api.service import DemoService, NotReady, SamplesMissing, demo_service
from app.core.analyze_receipt import AnalysisFailed
from app.core.answer_question import AnswerFailed
from app.core.policy_answer import DraftCitation
from app.settings import Mode
from tests.answers import record_answer
from tests.web import send

COMMIT = "0123456789abcdef0123456789abcdef01234567"
POLICY = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
NOT_READY = {
    "code": "not_ready",
    "message": "La demo no está disponible: no se pudieron cargar sus datos.",
}


@pytest.fixture
def data(data_dir: Path, tmp_path: Path) -> Path:
    """A copy that a test can damage."""
    return shutil.copytree(data_dir, tmp_path / "data")


@pytest.fixture
def not_ready() -> FastAPI:
    return create_app(None, Mode.PUBLIC, COMMIT)


# The route.


@pytest.mark.parametrize("mode", Mode)
def test_health_gives_the_mode_and_the_commit_and_nothing_else(
    mode: Mode, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COMMIT", "f" * 40)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-key")

    response = send(create_app(demo_service(data_dir), mode, COMMIT), "GET", "/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": mode.value, "commit": COMMIT}


def test_an_app_that_was_not_packaged_does_not_know_its_commit(data_dir: Path) -> None:
    health = send(create_app(demo_service(data_dir), Mode.PUBLIC), "GET", "/api/health").json()

    assert health["commit"] == "unknown"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/health"),
        ("GET", "/api/catalog"),
        ("POST", "/api/samples/nomina-004/analysis"),
        ("POST", "/api/questions/Q01/answer"),
        ("POST", "/api/receipts/analysis"),
        ("POST", "/api/questions/answer"),
        ("DELETE", "/api/anything"),
    ],
)
def test_without_its_data_every_route_of_the_api_says_that_it_is_not_ready(
    method: str, path: str, not_ready: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = send(not_ready, method, f"{path}?question=ZUQX850230AB4")

    assert (response.status_code, response.json()) == (503, NOT_READY)
    assert response.headers.get_list("content-security-policy") == [POLICY]
    assert "ZUQX" not in logs.text


def test_without_its_data_the_page_still_loads_to_say_why(not_ready: FastAPI) -> None:
    for path in ("/", "/static/app.js", "/static/app.css"):
        assert send(not_ready, "GET", path).status_code == 200


def test_the_routes_of_an_app_without_data_are_those_of_the_app(
    data_dir: Path, not_ready: FastAPI
) -> None:
    """Any new route of the API has to be not ready too."""
    ready = create_app(demo_service(data_dir), Mode.PUBLIC)
    listed = [route for route in ready.routes if isinstance(route, APIRoute)]
    api = [route for route in listed if route.path.startswith("/api/")]

    assert len(api) == 6
    for route in api:
        address = re.sub(r"\{\w+\}", "x", route.path)
        for method in route.methods or pytest.fail("a route without methods"):
            assert send(not_ready, method, address).status_code == 503


# What makes the data valid.


def test_the_committed_data_answers_every_listed_item(data_dir: Path) -> None:
    demo_service(data_dir).self_check()


def write(name: str, content: str) -> Callable[[Path], None]:
    def damage(data: Path) -> None:
        (data / name).write_text(content, encoding="utf-8")

    return damage


def delete(name: str) -> Callable[[Path], None]:
    return lambda data: (data / name).unlink()


def reject(name: str, result: str) -> Callable[[Path], None]:
    """Every recorded reply becomes one that did not have the schema."""

    def damage(data: Path) -> None:
        path = data / name
        recordings = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        rejected = {"outcome": "rejected", result: None, "rejection_code": "malformed"}
        lines = [json.dumps(recording | rejected) for recording in recordings]
        path.write_text("\n".join(lines), encoding="utf-8")

    return damage


@pytest.mark.parametrize(
    ("damage", "error"),
    [
        pytest.param(delete("corpus/nomina-022.pdf"), SamplesMissing, id="no sample"),
        pytest.param(delete("corpus/nomina-030.xml"), SamplesMissing, id="no XML"),
        pytest.param(write("corpus/nomina-030.pdf", "not a PDF"), NotReady, id="sample"),
        pytest.param(write("corpus/nomina-030.xml", "<not a CFDI"), NotReady, id="XML"),
        pytest.param(delete("recordings/extraction.jsonl"), AnalysisFailed, id="no receipts"),
        pytest.param(write("recordings/extraction.jsonl", "{"), ValueError, id="receipts"),
        pytest.param(
            reject("recordings/extraction.jsonl", "extraction"), NotReady, id="rejected receipts"
        ),
        pytest.param(
            reject("recordings/policy-answers.jsonl", "answer"), NotReady, id="rejected answers"
        ),
        pytest.param(delete("recordings/policy-answers.jsonl"), AnswerFailed, id="no answers"),
        pytest.param(write("recordings/policy-answers.jsonl", "{"), ValueError, id="answers"),
        pytest.param(write("policy/questions.json", "[]"), NotReady, id="no questions"),
        pytest.param(write("policy/questions.json", "{"), ValueError, id="questions"),
        pytest.param(delete("policy/embeddings.jsonl"), Exception, id="no vectors"),
        pytest.param(write("policy/embeddings.jsonl", "{"), ValueError, id="vectors"),
        pytest.param(delete("policy/politica-credito.md"), FileNotFoundError, id="no policy"),
        pytest.param(write("policy/politica-credito.md", "nothing"), Exception, id="policy"),
    ],
)
def test_damaged_data_is_not_ready(
    damage: Callable[[Path], None], error: type[Exception], data: Path
) -> None:
    damage(data)

    with pytest.raises(error):
        demo_service(data).self_check()


def test_the_last_listed_question_is_checked_too(data: Path) -> None:
    """The others are answered, so only a complete check sees it."""
    path = data / "policy" / "questions.json"
    questions = json.loads(path.read_text(encoding="utf-8"))
    questions[-1]["text"] += " ¿Y en diciembre?"  # it has no vector
    path.write_text(json.dumps(questions), encoding="utf-8")

    with pytest.raises(AnswerFailed):
        demo_service(data).self_check()


def test_an_answer_that_the_checks_withhold_is_a_result(data: Path) -> None:
    """What a quote is worth is decided on each request. It does not make the data invalid."""
    record_answer(data, "¿Cuál es el tope de descuento?", "95%", DraftCitation("8", "95%"))

    demo_service(data).self_check()


def test_the_check_asks_nothing_of_a_live_model(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = demo_service(data_dir)

    def refuse(self: DemoService, *_: object) -> None:
        pytest.fail("the check used what the viewer sends")

    monkeypatch.setattr(DemoService, "analyze_upload", refuse)
    monkeypatch.setattr(DemoService, "answer_free", refuse)

    service.self_check()


# The commit.


def test_the_commit_is_read_from_the_package(tmp_path: Path) -> None:
    (tmp_path / "COMMIT").write_text(f"{COMMIT}\n", encoding="ascii")

    assert package_commit(tmp_path / "COMMIT") == COMMIT


@pytest.mark.parametrize("content", [b"", b"main", b"\xff\xfe", b"KEY=value", b"0" * 41])
def test_what_is_not_a_commit_is_not_shown(content: bytes, tmp_path: Path) -> None:
    (tmp_path / "COMMIT").write_bytes(content)

    assert package_commit(tmp_path / "COMMIT") == "unknown"
    assert package_commit(tmp_path / "missing") == "unknown"
