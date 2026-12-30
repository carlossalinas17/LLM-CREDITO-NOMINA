"""Check the committed vectors against the texts they were made from, and make them again.

The check never runs the model. A vector that it accepts comes from this model id and from this
exact text, as far as the file says: only the tests marked `embed` compare its numbers.
"""

import math
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path

from app.core.ports import TextEmbedder
from app.infrastructure.dense_retriever import embedded_text
from app.infrastructure.embedding_vectors import EmbeddedText, VectorStore, text_sha256
from app.infrastructure.local_embedder import TextTooLong
from app.settings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_ID
from eval.policy_questions import load_policy, load_questions, load_trial_questions


class VectorProblem(StrEnum):
    MISSING = "missing vector of"
    STALE = "stale vector of"
    MALFORMED = "malformed vector of"
    TEXT_TOO_LONG = "text too long for the vector of"


class VectorFailed(Exception):
    """Names the clause or the question. No text and no number is shown."""

    def __init__(self, subject: str, problem: VectorProblem) -> None:
        super().__init__(f"{problem} {subject.replace(':', ' ')}")


def require_current_vectors(data_dir: Path, store: VectorStore) -> None:
    """Raise on the first clause or question, trial ones included, without a usable vector."""
    for subject, text in _texts(data_dir):
        problem = _problem(store.of_subject(subject), text)
        if problem is not None:
            raise VectorFailed(subject, problem)


def write_vectors(data_dir: Path, store: VectorStore, embedder: TextEmbedder) -> tuple[int, int]:
    """Embed only what fails the check. Return how many were embedded and how many were kept.

    The file is written at the end, so a failure leaves it as it was.
    """
    vectors = []
    embedded = 0
    for subject, text in _texts(data_dir):
        vector = store.of_subject(subject)
        if vector is None or _problem(vector, text) is not None:
            vector = _embedded(subject, text, embedder)
            embedded += 1
        vectors.append(vector)
    store.replace_all(vectors)
    return embedded, len(vectors) - embedded


def _texts(data_dir: Path) -> Iterator[tuple[str, str]]:
    """Return every subject of the file with the exact text that is embedded for it."""
    for passage in load_policy(data_dir):
        yield f"clause:{passage.id}", embedded_text(passage)
    for question in load_questions(data_dir):
        yield f"question:{question.id}", embedded_text(question.text)
    for trial in load_trial_questions(data_dir):
        yield f"trial:{trial.id}", embedded_text(trial.text)


def _problem(found: EmbeddedText | None, text: str) -> VectorProblem | None:
    if found is None:
        return VectorProblem.MISSING
    if (found.model_id, found.text_sha256) != (EMBEDDING_MODEL_ID, text_sha256(text)):
        return VectorProblem.STALE
    usable = all(map(math.isfinite, found.vector)) and any(found.vector)
    if len(found.vector) != EMBEDDING_DIMENSIONS or not usable:
        return VectorProblem.MALFORMED
    return None


def _embedded(subject: str, text: str, embedder: TextEmbedder) -> EmbeddedText:
    try:
        vector = tuple(embedder.embed(text))
    except TextTooLong:
        raise VectorFailed(subject, VectorProblem.TEXT_TOO_LONG) from None
    made = EmbeddedText(
        model_id=EMBEDDING_MODEL_ID, subject=subject, text_sha256=text_sha256(text), vector=vector
    )
    problem = _problem(made, text)
    if problem is not None:
        raise VectorFailed(subject, problem)
    return made
