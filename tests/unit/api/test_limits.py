"""The size of a request is counted as it arrives, and it stops before the framework has it all."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Any

import httpx
import pytest
from fastapi import FastAPI, Request, UploadFile

from app.api.app import create_app
from app.api.errors import install_error_handlers
from app.api.limits import BodyLimit
from app.api.service import demo_service
from app.settings import MAX_BODY_BYTES, MAX_UPLOAD_BODY_BYTES, Mode
from tests.web import send

LIMIT = 1_000
UPLOAD_LIMIT = 300_000
CHUNK = 50_000
FORM = {"content-type": "multipart/form-data; boundary=b"}
HEAD = b'--b\r\nContent-Disposition: form-data; name="pdf"; filename="a.pdf"\r\n\r\n'
TAIL = b"\r\n--b--\r\n"
TOO_LARGE = {
    "code": "too_large",
    "message": (
        "La solicitud es demasiado grande. Un PDF puede tener hasta 5 MB, un XML hasta 1 MB "
        "y cualquier otra solicitud hasta 16 KB."
    ),
}


@dataclass
class Sent:
    """The chunks of a body, and how many bytes of them the app asked for."""

    chunks: Sequence[bytes]
    received: int = 0

    async def body(self) -> AsyncIterator[bytes]:
        for chunk in self.chunks:
            self.received += len(chunk)
            yield chunk


@dataclass
class Routes:
    """What got as far as a route."""

    app: FastAPI
    ran: list[str] = field(default_factory=list)


def add_routes(app: FastAPI) -> Routes:
    routes = Routes(app)

    @app.post("/upload")
    def upload(pdf: UploadFile) -> int:
        routes.ran.append("upload")
        return len(pdf.file.read())

    @app.post("/question")
    async def ask(request: Request) -> int:
        size = len(await request.body())
        routes.ran.append("question")
        return size

    return routes


@pytest.fixture
def limited() -> Routes:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(BodyLimit, default=LIMIT, by_path={"/upload": UPLOAD_LIMIT})
    return add_routes(app)


@pytest.fixture
def spooled(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The size of each piece that the framework wrote to its temporary files."""
    written: list[int] = []

    class Watched(SpooledTemporaryFile[bytes]):
        def write(self, content: Any) -> int:
            written.append(len(content))
            return super().write(content)

    monkeypatch.setattr("starlette.formparsers.SpooledTemporaryFile", Watched)
    return written


def post(app: FastAPI, path: str, sent: Sent, **headers: str) -> httpx.Response:
    names = {name.replace("_", "-"): value for name, value in headers.items()}
    return send(app, "POST", path, content=sent.body(), headers={**FORM, **names})


def form_of(size: int) -> Sent:
    """A form of exactly `size` bytes, sent in chunks."""
    content = b"0" * (size - len(HEAD) - len(TAIL))
    pieces = [content[at : at + CHUNK] for at in range(0, len(content), CHUNK)]
    return Sent([HEAD, *pieces, TAIL])


@pytest.mark.parametrize(
    ("path", "limit"), [("/question", LIMIT), ("/upload", UPLOAD_LIMIT)], ids=["other", "upload"]
)
def test_a_body_is_accepted_up_to_the_limit_of_its_route(
    path: str, limit: int, limited: Routes
) -> None:
    accepted = post(limited.app, path, form_of(limit))
    refused = post(limited.app, path, form_of(limit + 1))

    assert accepted.status_code == 200
    assert (refused.status_code, refused.json()) == (413, TOO_LARGE)
    assert limited.ran == [path.removeprefix("/")]  # only the one that was accepted


@pytest.mark.parametrize("declared", [None, "10"], ids=["no length", "a false length"])
def test_the_limit_acts_before_the_framework_has_read_the_form(
    declared: str | None, limited: Routes, spooled: list[int]
) -> None:
    sent = form_of(20 * UPLOAD_LIMIT)
    headers = {} if declared is None else {"content_length": declared}

    response = post(limited.app, "/upload", sent, **headers)

    assert (response.status_code, response.json()) == (413, TOO_LARGE)
    assert 0 < sum(spooled) <= UPLOAD_LIMIT
    assert sent.received <= UPLOAD_LIMIT + CHUNK  # the chunk that passed the limit was the last
    assert limited.ran == []


def test_a_length_that_was_only_declared_is_not_counted(limited: Routes) -> None:
    response = post(limited.app, "/upload", form_of(500), content_length="999999999")

    assert (response.status_code, limited.ran) == (200, ["upload"])


def test_the_demo_limits_every_route(data_dir: Path) -> None:
    """The question routes do not exist yet, so a route of the test reads the body."""
    routes = add_routes(create_app(demo_service(data_dir), Mode.LOCAL_REPLAY))

    accepted = post(routes.app, "/question", form_of(16 * 1024))
    refused = post(routes.app, "/question", form_of(16 * 1024 + 1))

    assert (accepted.status_code, refused.status_code) == (200, 413)
    assert refused.json() == TOO_LARGE
    assert MAX_BODY_BYTES == 16 * 1024
    assert MAX_UPLOAD_BODY_BYTES == (5 + 1) * 1024 * 1024 + 64 * 1024


def test_the_option_of_the_framework_believes_the_declared_length_and_has_no_code() -> None:
    """Why the demo has its own limit. When this fails, look at `max_body_size` again."""
    app = FastAPI(max_body_size=UPLOAD_LIMIT)
    install_error_handlers(app)
    routes = add_routes(app)
    small = form_of(500)

    declared = post(app, "/upload", small, content_length="999999999")
    counted = post(app, "/upload", form_of(UPLOAD_LIMIT + 1))

    assert (declared.status_code, declared.text) == (413, "Content Too Large")
    assert small.received == 0
    assert (counted.status_code, counted.json()) == (413, TOO_LARGE)
    assert routes.ran == []
