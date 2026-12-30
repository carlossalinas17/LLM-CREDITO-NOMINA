"""Join the lexical ranking and the embeddings ranking with reciprocal rank fusion.

Only positions count: the scores of the two rankings are not on the same scale.
"""

from collections import defaultdict
from collections.abc import Sequence
from fractions import Fraction
from typing import Protocol

from app.core.policy_document import Passage

# Fixed before any measurement, as the equal weight and the depth. None of them is tuned.
RRF_CONSTANT = 60


class PassageRanker(Protocol):
    def ranking(self, question: str) -> Sequence[tuple[Passage, float]]:
        """Return the complete ranking, best first."""


def fused(rankings: Sequence[Sequence[Passage]], depth: int) -> list[tuple[Passage, Fraction]]:
    """Return the passages of the first `depth` positions with their exact score, best first.

    The rest of each ranking is left out. The lexical one holds only the clauses that share a word
    with the question, and in a document of 20 clauses all of them would be before any other one.
    """
    scores: defaultdict[Passage, Fraction] = defaultdict(Fraction)
    for ranking in rankings:
        for position, passage in enumerate(ranking[:depth], start=1):
            scores[passage] += Fraction(1, RRF_CONSTANT + position)
    return sorted(scores.items(), key=lambda scored: (-scored[1], scored[0].number))


class HybridRetriever:
    """`limit` is both the depth taken from each ranking and the number of passages returned."""

    def __init__(self, rankers: Sequence[PassageRanker], limit: int) -> None:
        self._rankers = rankers
        self._limit = limit

    def retrieve(self, question: str) -> tuple[Passage, ...]:
        return tuple(passage for passage, _ in self.ranking(question)[: self._limit])

    def ranking(self, question: str) -> list[tuple[Passage, float]]:
        """Return every fused passage. The order comes from the exact scores, not the floats."""
        rankings = [
            [passage for passage, _ in ranker.ranking(question)] for ranker in self._rankers
        ]
        return [(passage, float(score)) for passage, score in fused(rankings, self._limit)]
