"""Fakes for the ports: each one returns the result it was built with.

The audit log needs no fake: the in-memory adapter already keeps what it was given.
"""

import pytest

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, ReadFailure
from app.core.receipt import RawExtraction


class FakeReader:
    def __init__(self, result: DocumentText | ReadFailure) -> None:
        self._result = result

    def read(self, content: bytes) -> DocumentText | ReadFailure:
        return self._result


class FakeExtractor:
    """Without a result, a call fails the test: the LLM must not run on an unread document."""

    def __init__(self, result: RawExtraction | ExtractionRejected | None) -> None:
        self._result = result

    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected:
        if self._result is None:
            # Not an Exception, so the code under test cannot catch it by accident.
            pytest.fail("the extractor was called")
        return self._result
