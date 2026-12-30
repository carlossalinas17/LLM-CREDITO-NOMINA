"""Rank every clause by the similarity between its vector and the one of the question.

The search is by meaning: a clause is found even when it shares no word with the question.
"""

import math
from collections.abc import Callable, Mapping, Sequence

from app.core.policy_document import Passage
from app.core.ports import TextEmbedder, VectorIndex

_SIMILARITY_DECIMALS = 9  # as the BM25 scores: a difference in the last bits is a tie


def clause_text(passage: Passage) -> str:
    """Return the text of a clause that is searched, the same one that BM25 indexes."""
    return f"{passage.heading} {passage.text}"


def embedded_text(source: Passage | str) -> str:
    """Return the exact text that is embedded for a clause or for a question.

    A committed vector is tied to a hash of this text, so nothing may build it another way.
    """
    return clause_text(source) if isinstance(source, Passage) else source


class ExactCosineIndex:
    """A VectorIndex that compares with every vector. There are about 20, so none is skipped."""

    def __init__(self, vectors: Mapping[str, Sequence[float]]) -> None:
        if len({len(vector) for vector in vectors.values()}) > 1:
            raise ValueError("the vectors do not have the same length")
        self._vectors = {id_: (tuple(vector), _norm(vector)) for id_, vector in vectors.items()}

    def nearest(self, vector: Sequence[float], limit: int) -> list[tuple[str, float]]:
        norm = _norm(vector)
        similarities = [
            (id_, _dot(vector, stored) / (norm * stored_norm))
            for id_, (stored, stored_norm) in self._vectors.items()
        ]
        return sorted(similarities, key=lambda found: -found[1])[:limit]


class DenseRetriever:
    """The clauses are embedded once, when it is built, and each question when it is asked."""

    def __init__(
        self,
        passages: Sequence[Passage],
        clauses: TextEmbedder,
        questions: TextEmbedder,
        limit: int,
        index_of: Callable[[Mapping[str, Sequence[float]]], VectorIndex] = ExactCosineIndex,
    ) -> None:
        self._passages = {passage.id: passage for passage in passages}
        self._questions = questions
        self._limit = limit
        self._index = index_of(
            {passage.id: clauses.embed(embedded_text(passage)) for passage in passages}
        )

    def retrieve(self, question: str) -> tuple[Passage, ...]:
        return tuple(passage for passage, _ in self.ranking(question)[: self._limit])

    def ranking(self, question: str) -> list[tuple[Passage, float]]:
        """Return every passage with its similarity to the question, best first."""
        vector = self._questions.embed(embedded_text(question))
        found = [
            (self._passages[id_], round(similarity, _SIMILARITY_DECIMALS))
            for id_, similarity in self._index.nearest(vector, len(self._passages))
        ]
        return sorted(found, key=lambda scored: (-scored[1], scored[0].number))


def _norm(vector: Sequence[float]) -> float:
    norm = math.sqrt(_dot(vector, vector))
    if not 0 < norm < math.inf:  # also false for NaN
        raise ValueError("a vector of zeros, or with a number that is not finite, has no direction")
    return norm


def _dot(one: Sequence[float], other: Sequence[float]) -> float:
    if len(one) != len(other):
        raise ValueError("the vectors do not have the same length")
    return math.fsum(a * b for a, b in zip(one, other, strict=True))
