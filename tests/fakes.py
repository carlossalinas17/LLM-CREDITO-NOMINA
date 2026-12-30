"""Fakes for the ports: each one returns the result it was built with.

The audit log needs no fake: the in-memory adapter already keeps what it was given.
"""

from types import SimpleNamespace
from typing import Any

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


class StubConverseClient:
    """Stands in for the Bedrock client: answers every request alike and keeps them all.

    The response has the documented shape. It has not been compared with a real one yet.
    """

    def __init__(
        self,
        *blocks: dict[str, Any],
        stop_reason: str = "end_turn",
        input_tokens: int = 900,
        output_tokens: int = 300,
        latency_ms: int = 1_200,
    ) -> None:
        self.requests: list[dict[str, Any]] = []
        self._response = {
            "output": {"message": {"role": "assistant", "content": list(blocks)}},
            "stopReason": stop_reason,
            "usage": {
                "inputTokens": input_tokens,
                "outputTokens": output_tokens,
                "totalTokens": input_tokens + output_tokens,
            },
            "metrics": {"latencyMs": latency_ms},
        }

    def converse(self, **request: Any) -> dict[str, Any]:
        self.requests.append(request)
        return self._response


class StubMessagesClient:
    """Stands in for the Anthropic client: answers every request alike and keeps them all.

    The response has the documented shape. It has not been compared with a real one yet.
    """

    def __init__(
        self,
        *blocks: SimpleNamespace,
        stop_reason: str = "end_turn",
        input_tokens: int = 900,
        output_tokens: int = 300,
    ) -> None:
        self.requests: list[dict[str, Any]] = []
        self.messages = self  # so that `client.messages.create` is the method below
        self._response = SimpleNamespace(
            content=list(blocks),
            stop_reason=stop_reason,
            usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
        )

    def create(self, **request: Any) -> SimpleNamespace:
        self.requests.append(request)
        return self._response


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)
