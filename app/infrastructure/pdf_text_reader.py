"""Read the text layer of a PDF, on this machine and exactly as the file holds it."""

import pypdfium2 as pdfium

from app.core.document import DocumentText
from app.core.ports import ReadFailure, ReadFailureCode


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
    with pdfium.PdfDocument(content) as document:
        return "\n".join(page.get_textpage().get_text_range() for page in document)
