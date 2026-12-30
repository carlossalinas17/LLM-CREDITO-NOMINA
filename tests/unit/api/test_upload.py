"""A receipt uploaded to a local mode without real calls, and what the public demo does with it."""

import hashlib
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.api.app import create_app
from app.api.service import demo_service
from app.core.document import DocumentText
from app.core.receipt import RawExtraction
from app.infrastructure.pdf_text_reader import page_count
from app.settings import Mode
from tests.corpus import pdf_with_pages
from tests.web import send

MB = 1024 * 1024
RFC = "ZUQX850230AB4"  # synthetic
URL = "http://127.0.0.1:8000/api/receipts/analysis"
FROM_THE_PAGE = {"X-Requested-With": "nomina-demo"}
PNG = b"\x89PNG\r\n\x1a\n" + bytes(MB - 8)
NO_RECORDING = {
    "code": "no_recording",
    "message": (
        "No hay una respuesta grabada para este contenido. "
        "Para obtener una nueva se necesita el modo con llamadas reales."
    ),
}


@pytest.fixture
def app(data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), Mode.LOCAL_REPLAY)


@pytest.fixture
def sample(data_dir: Path) -> bytes:
    """A receipt whose reply is recorded."""
    return (data_dir / "corpus" / "nomina-004.pdf").read_bytes()


def padded(pdf: bytes, size: int) -> bytes:
    """The same document in a file of `size` bytes: a comment, and its last lines again."""
    end = pdf[pdf.rindex(b"startxref") :]
    return pdf + b"\n%" + b"0" * (size - len(pdf) - len(end) - 3) + b"\n" + end


def upload(
    app: FastAPI, pdf: bytes, xml: bytes | None = None, name: str = "recibo.pdf", **options: Any
) -> httpx.Response:
    files = {"pdf": (name, pdf, "application/pdf")}
    if xml is not None:
        files["xml"] = ("recibo.xml", xml, "application/xml")
    return send(app, "POST", URL, files=files, headers=FROM_THE_PAGE, **options)


def reasons_of(result: dict[str, Any]) -> set[str]:
    reasons = [*result["receipt_reasons"]]
    for field in result["fields"]:
        reasons += field["decision"]["reasons"]
    return {reason["code"] for reason in reasons}


# What a local mode answers.


def test_a_recorded_receipt_gets_its_result(app: FastAPI, sample: bytes) -> None:
    response = upload(app, sample)

    assert response.status_code == 200
    result = response.json()
    assert result == send(app, "POST", "/api/samples/nomina-004/analysis").json()
    assert result["origin"] == {"code": "recorded", "label": "Respuesta grabada"}
    assert result["document_id"] == hashlib.sha256(sample).hexdigest()
    assert result["capacity"]["amount_cents"] == 477_199


@pytest.mark.parametrize(
    ("xml", "reasons"),
    [
        pytest.param(None, set(), id="without its XML"),
        pytest.param("nomina-030.xml", {"reference_mismatch"}, id="with its XML"),
        pytest.param(b"not an XML", {"reference_unreadable"}, id="with another file"),
        pytest.param(b" " * MB, {"reference_unreadable"}, id="with an XML of exactly 1 MB"),
    ],
)
def test_the_xml_is_optional_and_is_compared(
    xml: str | bytes | None, reasons: set[str], app: FastAPI, data_dir: Path
) -> None:
    """Only the XML of this receipt shows what was altered."""
    corpus = data_dir / "corpus"
    content = (corpus / xml).read_bytes() if isinstance(xml, str) else xml

    result = upload(app, (corpus / "nomina-030.pdf").read_bytes(), content).json()

    assert reasons_of(result) == reasons


def test_a_form_of_a_browser_without_an_xml_is_like_one_without_the_part(
    app: FastAPI, sample: bytes
) -> None:
    """A browser sends the input that was left empty, without a name and without content."""
    part = b'--b\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n\r\n%s\r\n'
    form = part % (b"pdf", b"recibo.pdf", sample) + part % (b"xml", b"", b"") + b"--b--\r\n"
    headers = {**FROM_THE_PAGE, "Content-Type": "multipart/form-data; boundary=b"}

    response = send(app, "POST", URL, content=form, headers=headers)

    assert response.json() == upload(app, sample).json()
    assert reasons_of(response.json()) == set()


def test_an_image_is_in_review_and_the_model_is_not_called(app: FastAPI) -> None:
    response = upload(app, PNG)

    assert response.status_code == 200
    result = response.json()
    assert len(PNG) == MB
    assert result["status"] == "needs_review"
    assert [reason["code"] for reason in result["receipt_reasons"]] == ["unreadable_document"]
    assert result["origin"] == {"code": "not_called", "label": "No se consultó al modelo"}


def test_a_readable_receipt_without_a_recording_is_not_a_result(
    app: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = upload(app, pdf_with_pages(f"RFC {RFC}"), name=f"{RFC}.pdf")

    assert (response.status_code, response.json()) == (409, NO_RECORDING)
    assert "POST /api/receipts/analysis 409" in logs.text
    assert RFC not in logs.text


def test_another_failure_is_not_a_missing_recording(
    data_dir: Path,
    sample: bytes,
    monkeypatch: pytest.MonkeyPatch,
    logs: pytest.LogCaptureFixture,
) -> None:
    class FaultyExtractor:
        def extract(self, document: DocumentText) -> RawExtraction:
            raise ValueError(f"unexpected text of {RFC}")

    monkeypatch.setattr("app.api.service.replay_extractor", lambda *_: FaultyExtractor())

    response = upload(create_app(demo_service(data_dir), Mode.LOCAL_REPLAY), sample)

    assert (response.status_code, response.json()["code"]) == (500, "internal_error")
    assert RFC not in response.text + logs.text


# The limits.


@pytest.mark.parametrize(
    ("pdf", "xml", "status", "code", "message"),
    [
        pytest.param(
            bytes(5 * MB + 1), None, 413, "pdf_too_large", "El PDF supera el límite de 5 MB.",
            id="PDF size",
        ),
        pytest.param(
            pdf_with_pages(*["NETO"] * 6),
            None,
            422,
            "too_many_pages",
            "El PDF supera el límite de 5 páginas.",
            id="PDF pages",
        ),
        pytest.param(
            pdf_with_pages("NETO"),
            bytes(MB + 1),
            413,
            "xml_too_large",
            "El XML supera el límite de 1 MB.",
            id="XML size",
        ),
        pytest.param(
            bytes(7 * MB),
            None,
            413,
            "too_large",
            "La solicitud es demasiado grande. Un PDF puede tener hasta 5 MB, un XML hasta 1 MB "
            "y cualquier otra solicitud hasta 16 KB.",
            id="whole request",
        ),
    ],
)  # fmt: skip
def test_a_file_over_a_limit_is_refused_with_the_limit(
    pdf: bytes, xml: bytes | None, status: int, code: str, message: str, app: FastAPI
) -> None:
    response = upload(app, pdf, xml)

    assert (response.status_code, response.json()) == (status, {"code": code, "message": message})


@pytest.mark.parametrize(
    ("pdf_size", "xml_size", "code", "opened"),
    [
        pytest.param(5 * MB + 1, None, "pdf_too_large", [], id="PDF over the limit"),
        pytest.param(5 * MB, MB + 1, "xml_too_large", [], id="XML over the limit"),
        pytest.param(5 * MB, MB, None, [5 * MB], id="both on the limit"),
    ],
)
def test_the_pages_are_counted_only_when_the_sizes_are_accepted(
    pdf_size: int,
    xml_size: int | None,
    code: str | None,
    opened: list[int],
    app: FastAPI,
    sample: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PDFium counts them, so it never opens a file that is too large."""
    counted: list[int] = []

    def count_and_note(pdf: bytes) -> int | None:
        counted.append(len(pdf))
        return page_count(pdf)

    monkeypatch.setattr("app.api.service.page_count", count_and_note)

    response = upload(app, padded(sample, pdf_size), None if xml_size is None else bytes(xml_size))

    assert (response.json().get("code"), counted) == (code, opened)


def test_a_file_on_the_limit_is_analyzed(app: FastAPI, sample: bytes) -> None:
    largest = padded(sample, 5 * MB)

    result = upload(app, largest).json()

    assert len(largest) == 5 * MB
    assert result["capacity"]["amount_cents"] == 477_199


def test_five_pages_are_not_too_many(app: FastAPI) -> None:
    response = upload(app, pdf_with_pages(*["NETO"] * 5))

    assert (response.status_code, response.json()) == (409, NO_RECORDING)


@pytest.mark.parametrize(
    "content",
    [
        pytest.param({}, id="nothing"),
        pytest.param({"files": {"xml": (f"{RFC}.xml", b"<a/>")}}, id="only the XML"),
        pytest.param({"data": {"pdf": RFC}}, id="a text instead of the file"),
        pytest.param({"json": {"pdf": RFC}}, id="JSON"),
    ],
)
def test_a_request_without_a_pdf_is_invalid(
    content: dict[str, Any], app: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = send(app, "POST", URL, headers=FROM_THE_PAGE, **content)

    assert response.status_code == 422
    assert response.json() == {
        "code": "invalid_request",
        "message": "La solicitud no tiene el formato esperado.",
    }
    assert RFC not in logs.text


# Who may upload.


def test_the_public_demo_refuses_an_upload_without_receiving_it(
    data_dir: Path, sample: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic")
    app = create_app(demo_service(data_dir), Mode.PUBLIC)
    request = httpx.Request("POST", URL, files={"pdf": sample}, headers=FROM_THE_PAGE)
    content = request.read()
    received: list[int] = []

    async def body() -> AsyncIterator[bytes]:
        received.append(len(content))
        yield content

    response = send(app, "POST", URL, content=body(), headers=request.headers)

    assert response.status_code == 403
    assert response.json() == {
        "code": "public_demo",
        "message": (
            "La demo pública no recibe archivos ni preguntas libres. "
            "Elija un elemento de sus listas."
        ),
    }
    assert received == []


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({"Host": "demo.example"}, id="another site"),
        pytest.param({"Host": "127.0.0.1.example:8000"}, id="a name that starts like it"),
        pytest.param({"Host": "example.localhost:8000"}, id="a name that ends like it"),
        pytest.param({"Host": "localhost:8000@demo.example"}, id="not a host"),
        pytest.param({"X-Requested-With": "XMLHttpRequest"}, id="another value"),
        pytest.param({"X-Requested-With": ""}, id="no value"),
    ],
)
def test_a_request_of_another_site_is_refused(
    headers: dict[str, str], app: FastAPI, sample: bytes
) -> None:
    response = send(app, "POST", URL, files={"pdf": sample}, headers={**FROM_THE_PAGE, **headers})

    assert response.status_code == 403
    assert response.json() == {
        "code": "forbidden_request",
        "message": "Esta solicitud solo se acepta desde la página de la demo en este equipo.",
    }


def test_a_form_without_the_header_of_the_page_is_refused(app: FastAPI, sample: bytes) -> None:
    assert send(app, "POST", URL, files={"pdf": sample}).json()["code"] == "forbidden_request"


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost:8000", "LOCALHOST", "[::1]:8000"])
def test_every_name_of_this_machine_is_accepted(host: str, app: FastAPI, sample: bytes) -> None:
    headers = {**FROM_THE_PAGE, "Host": host}

    assert send(app, "POST", URL, files={"pdf": sample}, headers=headers).status_code == 200


# What stays after the response.


@pytest.fixture
def temporary_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """The files that the framework opened on disk, all in `tmp_path`."""
    opened: list[Any] = []
    create = tempfile.TemporaryFile

    def create_and_note(*args: Any, **kwargs: Any) -> Any:
        opened.append(create(*args, **kwargs))
        return opened[-1]

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(tempfile, "TemporaryFile", create_and_note)
    return opened


def contents_of(directory: Path) -> dict[str, str]:
    return {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize(
    ("size", "headers", "status"),
    [
        pytest.param(2 * MB, FROM_THE_PAGE, 200, id="analyzed"),
        pytest.param(5 * MB + 1, FROM_THE_PAGE, 413, id="file over the limit"),
        pytest.param(7 * MB, FROM_THE_PAGE, 413, id="request over the limit"),
        pytest.param(2 * MB, {}, 403, id="refused"),
    ],
)
def test_an_upload_leaves_no_file(
    size: int,
    headers: dict[str, str],
    status: int,
    app: FastAPI,
    sample: bytes,
    data_dir: Path,
    tmp_path: Path,
    temporary_files: list[Any],
) -> None:
    before = contents_of(data_dir)
    request = httpx.Request("POST", URL, files={"pdf": padded(sample, size)}, headers=headers)
    content = request.read()

    async def body() -> AsyncIterator[bytes]:  # in pieces, as a server receives it
        for start in range(0, len(content), 64 * 1024):
            yield content[start : start + 64 * 1024]

    response = send(app, "POST", URL, content=body(), headers=request.headers)

    assert response.status_code == status
    assert len(temporary_files) == 1  # over 1 MB, the framework does use the disk
    assert temporary_files[0].closed
    assert list(tmp_path.iterdir()) == []
    assert any("extraction.jsonl" in name for name in before)
    assert contents_of(data_dir) == before
