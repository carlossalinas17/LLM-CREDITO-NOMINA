"""Fakes for the ports: each one returns the result it was built with.

The audit log needs no fake: the in-memory adapter already keeps what it was given.
"""

import hashlib
from collections.abc import Iterator, Mapping, Sequence
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.document import DocumentText
from app.core.policy_answer import AnswerDraft
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, ExtractionRejected, ReadFailure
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


class FakePassageRetriever:
    """Finds the same passages for every question, best first, and keeps the questions."""

    def __init__(self, *passages: Passage) -> None:
        self.questions: list[str] = []
        self._passages = passages

    def retrieve(self, question: str) -> Sequence[Passage]:
        self.questions.append(question)
        return self._passages


class FakeAnswerWriter:
    """Keeps every request. Without a result, a call fails the test, as in FakeExtractor."""

    def __init__(self, result: AnswerDraft | AnswerRejected | None) -> None:
        self.requests: list[tuple[str, tuple[Passage, ...]]] = []
        self._result = result

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft | AnswerRejected:
        if self._result is None:
            pytest.fail("the answer writer was called")
        self.requests.append((question, tuple(passages)))
        return self._result


class FakeEmbedder:
    """Keeps every text it is asked for.

    With vectors, any other text fails the test. Without them, a vector is made from a hash of the
    text: it is the same each time, and it says nothing about the meaning.
    """

    def __init__(self, vectors: Mapping[str, Sequence[float]] | None = None) -> None:
        self.texts: list[str] = []
        self._vectors = vectors

    def embed(self, text: str) -> Sequence[float]:
        self.texts.append(text)
        if self._vectors is None:
            return [byte + 1.0 for byte in hashlib.sha256(text.encode()).digest()[:4]]
        if text not in self._vectors:
            pytest.fail("the embedder was called with a text that has no vector")
        return self._vectors[text]


class StubEmbeddingModel:
    """Stands in for the model of the embedding package: a vector per text, and words as tokens.

    Like the real one, it never counts more tokens than it reads.
    """

    def __init__(self, input_tokens: int = 128) -> None:
        self.texts: list[str] = []
        self._input_tokens = input_tokens

    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        for text in documents:
            self.texts.append(text)
            yield [(byte + 1) / 3 for byte in hashlib.sha256(text.encode()).digest()[:4]]

    def token_count(self, texts: Sequence[str]) -> int:
        return sum(min(len(text.split()), self._input_tokens) for text in texts)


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
