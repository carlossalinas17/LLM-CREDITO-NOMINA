"""Read the text layer of a PDF, on this machine and exactly as the file holds it."""

from threading import Lock

import pypdfium2 as pdfium

from app.core.document import DocumentText
from app.core.ports import ReadFailure, ReadFailureCode

# PDFium is not thread-safe, whatever the document or the reader. Every call to it holds this lock.
_PDFIUM = Lock()


class PdfTextReader:
    """A DocumentReader for digital PDFs. A scan has no text layer, so it yields no text."""

    def read(self, content: bytes) -> DocumentText | ReadFailure:
        try:
            text = _text_of(content)
        except pdfium.PdfiumError:
            # Not a PDF, damaged or locked by a password. The message is dropped.
            return ReadFailure(ReadFailureCode.UNREADABLE_DOCUMENT)
        if not text.strip():
            return ReadFailure(ReadFailureCode.NO_READABLE_TEXT)
        return DocumentText(text)


def _text_of(content: bytes) -> str:
    with _PDFIUM, pdfium.PdfDocument(content) as document:
        return "\n".join(page.get_textpage().get_text_range() for page in document)


def page_count(content: bytes) -> int | None:
    """None when it is not a PDF that can be opened, which is for the reader to report."""
    try:
        with _PDFIUM, pdfium.PdfDocument(content) as document:
            return len(document)
    except pdfium.PdfiumError:
        return None
