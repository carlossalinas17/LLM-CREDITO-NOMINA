"""What every TextEmbedder must do. To cover another embedder, add it to EMBEDDERS.

Each entry builds an embedder that has a vector for every text of TEXTS.
"""

import math
import socket
from pathlib import Path

import pytest

from app.core.ports import TextEmbedder
from app.infrastructure.embedding_vectors import (
    CommittedEmbedder,
    EmbeddedText,
    VectorStore,
    text_sha256,
)
from app.infrastructure.local_embedder import LocalEmbedder
from app.settings import EMBEDDING_INPUT_TOKENS
from eval.wiring import embedding_model
from tests.fakes import FakeEmbedder, StubEmbeddingModel

TEXTS = ("Tope El tope es 40%.", "Plazo El plazo es de 36 meses.", "¿Cuánto me prestan?")


def fake(directory: Path) -> TextEmbedder:
    return FakeEmbedder()


def committed(directory: Path) -> TextEmbedder:
    made_by = FakeEmbedder()
    store = VectorStore(directory / "embeddings.jsonl")
    store.replace_all(
        EmbeddedText(
            model_id="fake-embedding-model@1",
            subject=f"question:{position}",
            text_sha256=text_sha256(text),
            vector=tuple(made_by.embed(text)),
        )
        for position, text in enumerate(TEXTS)
    )
    return CommittedEmbedder(store, "fake-embedding-model@1")


def local(directory: Path) -> TextEmbedder:
    return LocalEmbedder(StubEmbeddingModel, EMBEDDING_INPUT_TOKENS)


def local_model(directory: Path) -> TextEmbedder:
    """The real model. It runs only with `-m embed`, once `eval embed` has downloaded it."""
    # Here and not at the top: without the package, only this entry is skipped.
    pytest.importorskip("fastembed")
    return LocalEmbedder(embedding_model, EMBEDDING_INPUT_TOKENS)


EMBEDDERS = [
    pytest.param(fake, id="fake"),
    pytest.param(committed, id="committed"),
    pytest.param(local, id="local"),
    pytest.param(local_model, id="local-model", marks=pytest.mark.embed),
]


@pytest.fixture(params=EMBEDDERS)
def embedder(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> TextEmbedder:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    built: TextEmbedder = request.param(tmp_path)
    return built


def test_every_vector_has_the_same_length_and_finite_numbers(embedder: TextEmbedder) -> None:
    vectors = [embedder.embed(text) for text in TEXTS]

    assert len({len(vector) for vector in vectors}) == 1
    assert all(vectors)  # none is empty
    assert all(math.isfinite(number) for vector in vectors for number in vector)
    assert all(any(vector) for vector in vectors)  # a vector of zeros has no direction


def test_the_same_text_gives_the_same_vector(embedder: TextEmbedder) -> None:
    first = [list(embedder.embed(text)) for text in TEXTS]

    assert first == [list(embedder.embed(text)) for text in TEXTS]
    assert first[0] != first[1]
