"""What every TextEmbedder must do. To cover another embedder, add it to EMBEDDERS.

Each entry builds an embedder that has a vector for every text of TEXTS.
"""

import math
import socket

import pytest

from app.core.ports import TextEmbedder
from tests.fakes import FakeEmbedder

TEXTS = ("Tope El tope es 40%.", "Plazo El plazo es de 36 meses.", "¿Cuánto me prestan?")


def fake() -> TextEmbedder:
    return FakeEmbedder()


EMBEDDERS = [pytest.param(fake, id="fake")]


@pytest.fixture(params=EMBEDDERS)
def embedder(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> TextEmbedder:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    built: TextEmbedder = request.param()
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
