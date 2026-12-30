"""Committed vectors, so that a known text is embedded without the model.

Each vector is tied to its model and to a hash of the exact text that was embedded. A text or a
model that changed has no vector: an old one is never returned in its place.
"""

import hashlib
import json
from collections.abc import Iterable, Sequence
from contextlib import suppress
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.core.ports import TextEmbedder
from app.infrastructure.atomic_file import replace_text

_VECTOR_DECIMALS = 6


class VectorMissing(Exception):
    """No vector is committed for this text and model. The text itself is not shown."""

    def __init__(self, text_sha256: str) -> None:
        super().__init__(f"text {text_sha256}: no committed vector")


class EmbeddedText(BaseModel):
    # A damaged line must not repeat its values in the error.
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    model_id: str
    subject: str  # clause:<number>, question:<id> or trial:<id>
    text_sha256: str
    vector: tuple[float, ...]


def text_sha256(text: str) -> str:
    # "surrogatepass": text that is not valid Unicode still gets a hash instead of an error.
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


class VectorStore:
    """A JSON Lines file with one vector per subject. A line that is not valid fails it all."""

    def __init__(self, path: Path) -> None:
        self._path = path
        lines = path.read_text(encoding="utf-8").split("\n") if path.exists() else []
        self._keep(EmbeddedText.model_validate_json(line) for line in lines if line)

    def of_subject(self, subject: str) -> EmbeddedText | None:
        return self._by_subject.get(subject)

    def find(self, model_id: str, text_sha256: str) -> EmbeddedText | None:
        return self._by_text.get((model_id, text_sha256))

    def replace_all(self, vectors: Iterable[EmbeddedText]) -> None:
        """Write the file again with only these vectors. The same ones give the same bytes."""
        self._keep(_rounded(vector) for vector in vectors)
        lines = [
            json.dumps(kept.model_dump(), sort_keys=True, ensure_ascii=False)
            for _, kept in sorted(self._by_subject.items())
        ]
        replace_text(self._path, "".join(f"{line}\n" for line in lines))

    def _keep(self, vectors: Iterable[EmbeddedText]) -> None:
        self._by_subject = {vector.subject: vector for vector in vectors}
        self._by_text = {
            (vector.model_id, vector.text_sha256): vector for vector in self._by_subject.values()
        }


class CommittedEmbedder:
    """Answers from the committed vectors only. It holds no model, so it cannot compute one."""

    def __init__(self, store: VectorStore, model_id: str) -> None:
        self._store = store
        self._model_id = model_id

    def embed(self, text: str) -> tuple[float, ...]:
        sha256 = text_sha256(text)
        found = self._store.find(self._model_id, sha256)
        if found is None:
            raise VectorMissing(sha256)
        return found.vector


class CommittedThenLocal:
    """For questions outside the evaluation. A vector made here is returned and never kept."""

    def __init__(self, committed: CommittedEmbedder, local: TextEmbedder) -> None:
        self._committed = committed
        self._local = local

    def embed(self, text: str) -> Sequence[float]:
        with suppress(VectorMissing):
            return self._committed.embed(text)
        return self._local.embed(text)


def _rounded(vector: EmbeddedText) -> EmbeddedText:
    numbers = tuple(round(number, _VECTOR_DECIMALS) for number in vector.vector)
    return vector.model_copy(update={"vector": numbers})
