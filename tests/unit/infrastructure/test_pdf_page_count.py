"""The pages of a PDF are counted before it is analyzed. Another file has no page count."""

import pytest

from app.infrastructure.pdf_text_reader import page_count
from tests.corpus import pdf_with_pages


@pytest.mark.parametrize("pages", [1, 5, 6])
def test_every_page_counts_with_or_without_text(pages: int) -> None:
    assert page_count(pdf_with_pages("NETO", *[""] * (pages - 1))) == pages


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"not a PDF", id="text"),
        pytest.param(b"\x89PNG\r\n\x1a\n" + bytes(100), id="image"),
        pytest.param(pdf_with_pages("NETO")[:200], id="cut"),
        pytest.param(pdf_with_pages("NETO", password="synthetic"), id="locked"),
    ],
)
def test_a_file_that_cannot_be_opened_has_no_page_count(content: bytes) -> None:
    assert page_count(content) is None
