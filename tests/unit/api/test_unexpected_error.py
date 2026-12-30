"""An unexpected error leaves its type in the log, and nothing of what was being processed."""

import logging
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from opentelemetry.trace import NoOpTracer, Tracer, TracerProvider
from starlette.requests import Request
from starlette.types import ASGIApp

from app.api.app import RequestLog, create_app
from app.api.errors import install_error_handlers
from app.api.service import demo_service
from app.core.document import DocumentText
from app.core.receipt import RawExtraction
from app.settings import Mode
from tests.web import send

RFC = "ZUQX850230AB4"  # synthetic
LEAK = f"unexpected text of {RFC}"
INTERNAL_ERROR = {
    "code": "internal_error",
    "message": "Ocurrió un error inesperado. Intente de nuevo.",
}
SAMPLE = "/api/samples/nomina-004/analysis"


class FaultyExtractor:
    """Fails with an error that repeats data of the receipt."""

    def extract(self, document: DocumentText) -> RawExtraction:
        raise ValueError(LEAK)


@pytest.fixture
def failing_app(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    """The app of the demo, over an analysis that fails."""
    monkeypatch.setattr("app.api.service.replay_extractor", lambda *_: FaultyExtractor())
    return create_app(demo_service(data_dir), Mode.PUBLIC)


@pytest.fixture
def test_only_app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(RequestLog)

    @app.post("/documents/{name}")
    def fail(name: str) -> str:
        raise ValueError(LEAK)

    @app.get("/documents/{name}")
    def read(name: str) -> str:
        return "read"

    @app.get("/half")
    def answer_half() -> StreamingResponse:
        async def content() -> AsyncIterator[str]:
            yield "half"
            raise ValueError(LEAK)

        return StreamingResponse(content())

    return app


def without_times(logs: pytest.LogCaptureFixture) -> list[str]:
    lines = [record.getMessage() for record in logs.records if record.name.startswith("app.")]
    return [re.sub(r"\d+ ms$", "N ms", line) for line in lines]


def test_an_analysis_that_fails_gives_a_generic_error(
    failing_app: FastAPI, logs: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    response = send(failing_app, "POST", SAMPLE)

    assert (response.status_code, response.json()) == (500, INTERNAL_ERROR)
    shown = logs.text + "".join(capfd.readouterr())
    assert "ValueError" in shown
    assert RFC not in shown
    assert "unexpected text" not in shown


def test_an_error_of_a_route_is_logged_by_its_type_only(
    test_only_app: FastAPI, logs: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    response = send(test_only_app, "POST", f"/documents/{RFC}")

    assert (response.status_code, response.json()) == (500, INTERNAL_ERROR)
    assert without_times(logs) == [
        "unexpected error: ValueError",
        "POST /documents/{name} 500 N ms",
    ]
    shown = logs.text + "".join(capfd.readouterr())
    assert RFC not in shown
    assert "unexpected text" not in shown


@pytest.mark.parametrize(
    ("method", "url", "line"),
    [
        ("GET", f"/documents/{RFC}?question={RFC}", "GET /documents/{name} 200 N ms"),
        ("DELETE", f"/documents/{RFC}", "DELETE /documents/{name} 405 N ms"),
        ("GET", f"/{RFC}?question={RFC}", "GET unknown 404 N ms"),
        (RFC, "/", "unknown unknown 404 N ms"),  # a method is free text too
    ],
)
def test_a_request_has_one_line_without_anything_that_it_sent(
    method: str,
    url: str,
    line: str,
    test_only_app: FastAPI,
    logs: pytest.LogCaptureFixture,
) -> None:
    send(test_only_app, method, url)

    assert without_times(logs) == [line]
    assert RFC not in logs.text


class SpyTracerProvider(TracerProvider):
    """A provider that another package of the process configured."""

    def __init__(self) -> None:
        self.asked: list[object] = []

    def get_tracer(self, *args: Any, **kwargs: Any) -> Tracer:
        self.asked.append(args or kwargs)
        return NoOpTracer()


def test_the_telemetry_of_the_framework_is_off(
    failing_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It would export the URL of a request, with its query, and the message of an error."""
    provider = SpyTracerProvider()
    monkeypatch.setattr("opentelemetry.trace.get_tracer_provider", lambda: provider)

    send(FastAPI(), "GET", "/")
    asked_by_default = len(provider.asked)
    send(failing_app, "POST", SAMPLE)

    assert asked_by_default > 0
    assert len(provider.asked) == asked_by_default


# The same request to a real server, whose own log is read from its stderr.


@contextmanager
def served(app: ASGIApp, access_log: bool) -> Iterator[str]:
    """Run uvicorn on a free port of the loopback address, in a thread that ends with the test."""
    names = ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")
    before = {name: vars(logging.getLogger(name)).copy() for name in names}
    server = uvicorn.Server(uvicorn.Config(app, "127.0.0.1", 0, access_log=access_log))
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 10
        while not server.started:
            assert thread.is_alive() and monotonic() < deadline, "the server did not start"
            sleep(0.01)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(10)
        # uvicorn configures its loggers for the whole process, with the stderr of this test.
        for name, attributes in before.items():
            vars(logging.getLogger(name)).update(attributes)
    assert not thread.is_alive()


def test_a_server_shows_nothing_of_an_unexpected_error_nor_of_the_url(
    failing_app: FastAPI, capfd: pytest.CaptureFixture[str]
) -> None:
    with served(failing_app, access_log=False) as address:
        response = httpx.post(f"{address}{SAMPLE}?question={RFC}")

    assert (response.status_code, response.json()) == (500, INTERNAL_ERROR)
    output = "".join(capfd.readouterr())
    assert "Uvicorn running on" in output  # its log was captured
    assert RFC not in output
    assert "unexpected text" not in output
    assert "Traceback" not in output


def test_an_error_in_the_middle_of_a_response_does_not_start_another(
    test_only_app: FastAPI, logs: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    with (
        served(test_only_app, access_log=False) as address,
        pytest.raises(httpx.RemoteProtocolError),  # the body never ended
    ):
        httpx.get(f"{address}/half")

    assert without_times(logs) == ["unexpected error: ValueError", "GET /half 200 N ms"]
    output = "".join(capfd.readouterr())
    assert "unexpected text" not in logs.text + output
    assert "Traceback" not in output


def test_a_server_would_show_them_without_the_middleware_and_with_the_access_log(
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Why the design needs both: a handler of `Exception` is not enough."""
    app = FastAPI()

    @app.exception_handler(Exception)
    async def handle(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse(INTERNAL_ERROR, 500)

    @app.post("/fail")
    def fail() -> str:
        raise ValueError(LEAK)

    with served(app, access_log=True) as address:
        response = httpx.post(f"{address}/fail?question=plazo")

    assert (response.status_code, response.json()) == (500, INTERNAL_ERROR)
    output = "".join(capfd.readouterr())
    assert f"ValueError: {LEAK}" in output
    assert "/fail?question=plazo" in output
