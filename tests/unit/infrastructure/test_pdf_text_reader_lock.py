"""PDFium is not thread-safe, so only one document may be open at a time in the process."""

import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pypdfium2 as pdfium
import pytest

from app.core.document import DocumentText
from app.core.ports import ReadFailure, ReadFailureCode
from app.infrastructure.pdf_text_reader import PdfTextReader, page_count
from tests.corpus import pdf_with_pages

THREADS = 8


class OpenDocuments:
    """Counts the real documents that are open, from before PDFium opens one until it is closed."""

    def __init__(self) -> None:
        self.now = 0
        self.most = 0

    def opening(self) -> None:
        self.now += 1
        self.most = max(self.most, self.now)
        time.sleep(0.01)  # lets the other threads run while this document is open


@pytest.fixture
def documents(monkeypatch: pytest.MonkeyPatch) -> Iterator[OpenDocuments]:
    counted = OpenDocuments()
    real = pdfium.PdfDocument

    class CountedDocument(real):  # type: ignore[misc, valid-type]
        def __init__(self, content: bytes) -> None:
            counted.opening()
            try:
                super().__init__(content)
            except pdfium.PdfiumError:
                counted.now -= 1
                raise

        def __exit__(self, *error: object) -> None:
            super().__exit__(*error)
            counted.now -= 1

    monkeypatch.setattr(pdfium, "PdfDocument", CountedDocument)
    yield counted


def read_at_once(contents: list[bytes]) -> list[DocumentText | ReadFailure]:
    """Read every content in its own thread, with its own reader, all started together."""
    start = Barrier(len(contents))

    def read(content: bytes) -> DocumentText | ReadFailure:
        start.wait(timeout=10)
        return PdfTextReader().read(content)

    with ThreadPoolExecutor(len(contents)) as pool:
        return list(pool.map(read, contents))


def test_simultaneous_reads_open_one_document_at_a_time(documents: OpenDocuments) -> None:
    results = read_at_once([pdf_with_pages(f"NETO {number}") for number in range(THREADS)])

    assert results == [DocumentText(f"NETO {number}") for number in range(THREADS)]
    assert (documents.most, documents.now) == (1, 0)


def test_a_file_that_cannot_be_opened_does_not_block_the_next_one(
    documents: OpenDocuments,
) -> None:
    results = read_at_once([b"not a PDF", pdf_with_pages("NETO")] * (THREADS // 2))

    unreadable = ReadFailure(ReadFailureCode.UNREADABLE_DOCUMENT)
    assert results == [unreadable, DocumentText("NETO")] * (THREADS // 2)
    assert (documents.most, documents.now) == (1, 0)


def test_counting_the_pages_waits_for_the_documents_that_are_open(
    documents: OpenDocuments,
) -> None:
    contents = [pdf_with_pages(*["NETO"] * (1 + number)) for number in range(THREADS)]
    start = Barrier(THREADS)

    def count(content: bytes) -> int | None:
        start.wait(timeout=10)
        return page_count(content)

    with ThreadPoolExecutor(THREADS) as pool:
        counts = list(pool.map(count, contents))

    assert counts == [1 + number for number in range(THREADS)]
    assert (documents.most, documents.now) == (1, 0)
