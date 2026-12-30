"""The adapter of the embedding model that runs on this machine, with a stub in its place."""

import hashlib
import traceback
from collections.abc import Iterator, Sequence
from typing import Any, SupportsIndex

import pytest

from app.infrastructure.local_embedder import (
    EmbeddingModel,
    EmbeddingModelUnavailable,
    LocalEmbedder,
    TextTooLong,
)
from tests.fakes import StubEmbeddingModel

QUESTION = "¿Cuánto le prestan a ZUQX850230AB4?"
INPUT_TOKENS = 8


class NumpyLike(float):
    """A number that rounds to its own type, as the ones of the embedding package."""

    def __round__(self, ndigits: SupportsIndex | None = None) -> Any:
        return NumpyLike(round(float(self), ndigits))


class FixedModel(StubEmbeddingModel):
    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        return iter([[NumpyLike(1 / 3), NumpyLike(-2 / 3), NumpyLike(4e-7)] for _ in documents])


class FailingModel(StubEmbeddingModel):
    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        raise RuntimeError(f"cannot run {documents}")


class SilentModel(StubEmbeddingModel):
    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        return iter([])


def test_the_vector_has_python_floats_with_the_decimals_of_a_committed_one() -> None:
    vector = LocalEmbedder(FixedModel, INPUT_TOKENS).embed(QUESTION)

    assert vector == (0.333333, -0.666667, 0.0)
    assert {type(number) for number in vector} == {float}


def test_the_model_gets_exactly_the_text() -> None:
    model = StubEmbeddingModel()

    vector = LocalEmbedder(lambda: model, INPUT_TOKENS).embed("  ¿Y el PLAZO?\n")

    assert model.texts == ["  ¿Y el PLAZO?\n"]
    digest = hashlib.sha256("  ¿Y el PLAZO?\n".encode()).digest()
    assert vector == tuple(round((byte + 1) / 3, 6) for byte in digest[:4])


def test_the_model_is_loaded_once_and_only_when_a_text_is_embedded() -> None:
    loaded: list[StubEmbeddingModel] = []

    def load() -> EmbeddingModel:
        loaded.append(StubEmbeddingModel())
        return loaded[-1]

    embedder = LocalEmbedder(load, INPUT_TOKENS)
    assert loaded == []

    embedder.embed("¿Y el plazo?")
    embedder.embed("¿Y el monto?")

    assert [model.texts for model in loaded] == [["¿Y el plazo?", "¿Y el monto?"]]


def not_installed() -> EmbeddingModel:
    raise ImportError("No module named 'fastembed'")


def not_downloaded() -> EmbeddingModel:
    raise OSError("the files are not in C:/Users/someone")


@pytest.mark.parametrize(
    "load",
    [not_installed, not_downloaded, FailingModel, SilentModel],
    ids=lambda load: load.__name__,
)
def test_a_model_that_cannot_answer_is_one_typed_error_without_the_text_or_the_cause(
    load: type[StubEmbeddingModel],
) -> None:
    with pytest.raises(EmbeddingModelUnavailable) as failure:
        LocalEmbedder(load, INPUT_TOKENS).embed(QUESTION)

    assert failure.value.__context__ is None
    shown = "".join(traceback.format_exception(failure.value))
    assert "ZUQX850230AB4" not in shown.split("EmbeddingModelUnavailable: ")[1]
    assert str(failure.value) == "the embedding model is not installed or cannot run"


@pytest.mark.parametrize("words", [8, 9, 300])
def test_a_text_that_the_model_would_cut_is_refused_without_repeating_it(words: int) -> None:
    """The model counts no more tokens than it reads, so a full input may already be a cut one."""
    model = StubEmbeddingModel(INPUT_TOKENS)

    with pytest.raises(TextTooLong) as failure:
        LocalEmbedder(lambda: model, INPUT_TOKENS).embed("ZUQX850230AB4 " * words)

    assert model.texts == []
    assert failure.value.__context__ is None
    assert str(failure.value) == "the text does not fit in the embedding model"


def test_a_text_that_fits_is_embedded() -> None:
    model = StubEmbeddingModel(INPUT_TOKENS)

    assert len(LocalEmbedder(lambda: model, INPUT_TOKENS).embed("plazo " * 7)) == 4
