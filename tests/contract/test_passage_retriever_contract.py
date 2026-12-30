"""What every PassageRetriever must do. To cover another retriever, add it to RETRIEVERS.

Each entry builds a retriever over DOCUMENT, where every clause matches QUESTION.
"""

import socket

import pytest

from app.core.policy_document import Passage
from app.core.ports import PassageRetriever
from app.infrastructure.bm25_retriever import Bm25Retriever
from app.infrastructure.dense_retriever import DenseRetriever
from app.infrastructure.hybrid_retriever import HybridRetriever
from app.settings import PASSAGES_SENT
from tests.fakes import FakeEmbedder, FakePassageRetriever

DOCUMENT = tuple(
    Passage(number, f"Préstamo {number}", "Los préstamos se descuentan de la nómina.")
    for number in range(1, PASSAGES_SENT + 3)
)
QUESTION = "¿Cómo se descuenta un préstamo?"


def fake() -> PassageRetriever:
    return FakePassageRetriever(*DOCUMENT[:PASSAGES_SENT])


def bm25() -> PassageRetriever:
    return Bm25Retriever(DOCUMENT, PASSAGES_SENT)


def embeddings() -> DenseRetriever:
    return DenseRetriever(DOCUMENT, FakeEmbedder(), FakeEmbedder(), PASSAGES_SENT)


def hybrid() -> PassageRetriever:
    return HybridRetriever((Bm25Retriever(DOCUMENT, PASSAGES_SENT), embeddings()), PASSAGES_SENT)


RETRIEVERS = [
    pytest.param(fake, id="fake"),
    pytest.param(bm25, id="bm25"),
    pytest.param(embeddings, id="embeddings"),
    pytest.param(hybrid, id="hybrid"),
]


@pytest.fixture(params=RETRIEVERS)
def retriever(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> PassageRetriever:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    built: PassageRetriever = request.param()
    return built


def test_at_most_five_passages_of_the_document_without_repeats(retriever: PassageRetriever) -> None:
    passages = retriever.retrieve(QUESTION)

    assert len(passages) == PASSAGES_SENT == 5  # the document has more that match
    assert set(passages) <= set(DOCUMENT)
    assert len(set(passages)) == len(passages)


def test_the_same_question_gives_the_same_passages(retriever: PassageRetriever) -> None:
    first = list(retriever.retrieve(QUESTION))

    assert first == list(retriever.retrieve(QUESTION))
    assert first
