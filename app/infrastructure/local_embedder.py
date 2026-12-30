"""Make the vector of a text with the embedding model that runs on this machine.

It is for the texts without a committed vector. Nothing is sent, kept or logged.
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Protocol

from app.infrastructure.embedding_vectors import VECTOR_DECIMALS


class EmbeddingModelUnavailable(Exception):
    """A text needs the local model, and it is not installed or cannot run."""

    def __init__(self) -> None:
        super().__init__("the embedding model is not installed or cannot run")


class TextTooLong(Exception):
    """The model would read only the beginning of the text."""

    def __init__(self) -> None:
        super().__init__("the text does not fit in the embedding model")


class EmbeddingModel(Protocol):
    """The part of `fastembed.TextEmbedding` that is used."""

    def embed(self, documents: Sequence[str]) -> Iterable[Iterable[float]]: ...

    def token_count(self, texts: Sequence[str]) -> int:
        """Count the tokens that are read, so never more than the model accepts."""


class LocalEmbedder:
    """The model is loaded with the first text, because loading it takes seconds."""

    def __init__(self, load: Callable[[], EmbeddingModel], input_tokens: int) -> None:
        self._load = load
        self._input_tokens = input_tokens
        self._model: EmbeddingModel | None = None

    def embed(self, text: str) -> tuple[float, ...]:
        vector = self._vector(text)
        # Raised here, outside the handler: the original error could repeat the text.
        if vector is None:
            raise EmbeddingModelUnavailable
        return vector

    def _vector(self, text: str) -> tuple[float, ...] | None:
        """Return nothing when the model fails, whatever the reason."""
        try:
            if self._model is None:
                self._model = self._load()
            # A count equal to the limit may be the one of a text that was cut.
            if self._model.token_count([text]) < self._input_tokens:
                (vector,) = self._model.embed([text])
                return tuple(round(float(number), VECTOR_DECIMALS) for number in vector)
        except Exception:
            return None
        raise TextTooLong
