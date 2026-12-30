"""What every DocumentReader must do. To cover another reader, add it to READERS."""

from collections.abc import Callable

import pytest

from app.core.document import DocumentText
from app.core.ports import DocumentReader, ReadFailure, ReadFailureCode
from app.infrastructure.pdf_text_reader import PdfTextReader
from tests.corpus import pdf_with_pages

READERS = [pytest.param(PdfTextReader, id="pdf text")]


@pytest.fixture(params=READERS)
def reader(request: pytest.FixtureRequest) -> DocumentReader:
    build: Callable[[], DocumentReader] = request.param
    return build()


def test_a_page_that_prints_text_is_read(reader: DocumentReader) -> None:
    document = reader.read(pdf_with_pages("NETO A PAGAR 10,000.00"))

    assert isinstance(document, DocumentText)
    assert "10,000.00" in document.text


@pytest.mark.parametrize("pages", [("",), ("", ""), ("   ",)], ids=["one", "two", "only spaces"])
def test_blank_pages_have_no_readable_text(reader: DocumentReader, pages: tuple[str, ...]) -> None:
    assert reader.read(pdf_with_pages(*pages)) == ReadFailure(ReadFailureCode.NO_READABLE_TEXT)


@pytest.mark.parametrize(
    "content",
    [b"", b"not a PDF", b"%PDF-1.7\n", pdf_with_pages("NETO", password="secret")],
    ids=["empty", "another format", "header only", "password"],
)
def test_a_file_that_cannot_be_opened_is_unreadable(reader: DocumentReader, content: bytes) -> None:
    assert reader.read(content) == ReadFailure(ReadFailureCode.UNREADABLE_DOCUMENT)
