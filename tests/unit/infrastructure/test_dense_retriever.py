"""The embeddings ranking: exact cosine over the clauses, with vectors written by hand."""

import math
from collections.abc import Mapping, Sequence

import pytest

from app.core.policy_document import Passage
from app.infrastructure.dense_retriever import (
    DenseRetriever,
    ExactCosineIndex,
    clause_text,
    embedded_text,
)
from tests.fakes import FakeEmbedder

LIMIT = 5
QUESTION = "¿Cuánto me prestan?"

CAP = Passage(2, "Tope", "El tope es 40%.")
AMOUNT = Passage(9, "Monto", "Se prestan hasta 150,000.00 pesos.")
TERM = Passage(10, "Plazo", "El plazo es de 36 meses.")


def retriever(
    clauses: Mapping[Passage, Sequence[float]],
    questions: Mapping[str, Sequence[float]],
    limit: int = LIMIT,
) -> DenseRetriever:
    vectors = {embedded_text(passage): vector for passage, vector in clauses.items()}
    return DenseRetriever(tuple(clauses), FakeEmbedder(vectors), FakeEmbedder(questions), limit)


@pytest.mark.parametrize(
    ("one", "other", "similarity"),
    [
        ((3.0, 4.0), (4.0, 3.0), 0.96),  # 24 / (5 * 5)
        ((1.0, 0.0), (0.0, 1.0), 0.0),
        ((1.0, 0.0), (2.0, 0.0), 1.0),  # the length of a vector does not count
    ],
)
def test_the_similarity_is_the_cosine_computed_by_hand(
    one: tuple[float, ...], other: tuple[float, ...], similarity: float
) -> None:
    assert ExactCosineIndex({"a": one}).nearest(other, 1) == [("a", similarity)]
    assert ExactCosineIndex({"a": other}).nearest(one, 1) == [("a", similarity)]


def test_the_index_gives_the_closest_ids_first_up_to_the_limit() -> None:
    index = ExactCosineIndex({"far": (0.0, 1.0), "near": (1.0, 0.0), "between": (3.0, 4.0)})

    assert index.nearest((1.0, 0.0), 2) == [("near", 1.0), ("between", 0.6)]


def test_a_vector_of_zeros_is_refused() -> None:
    with pytest.raises(ValueError, match="no direction"):
        ExactCosineIndex({"a": (1.0, 0.0), "b": (0.0, 0.0)})
    with pytest.raises(ValueError, match="no direction"):
        ExactCosineIndex({"a": (1.0, 0.0)}).nearest((0.0, 0.0), 1)


def test_vectors_of_other_lengths_are_refused() -> None:
    with pytest.raises(ValueError, match="same length"):
        ExactCosineIndex({"a": (1.0, 0.0), "b": (1.0, 0.0, 0.0)})
    with pytest.raises(ValueError, match="same length"):
        ExactCosineIndex({"a": (1.0, 0.0)}).nearest((1.0, 0.0, 0.0), 1)


def test_the_embedded_text_is_the_heading_and_text_of_a_clause_or_the_question_as_written() -> None:
    assert embedded_text(CAP) == clause_text(CAP) == "Tope El tope es 40%."
    assert embedded_text("  ¿CUÁNTO me prestan?\n") == "  ¿CUÁNTO me prestan?\n"


def test_every_clause_is_ranked_by_its_similarity() -> None:
    dense = retriever(
        {CAP: (0.0, 1.0), AMOUNT: (3.0, 4.0), TERM: (4.0, 3.0)}, {QUESTION: (1.0, 0.0)}
    )

    assert dense.ranking(QUESTION) == [(TERM, 0.8), (AMOUNT, 0.6), (CAP, 0.0)]
    assert dense.retrieve(QUESTION) == (TERM, AMOUNT, CAP)


def test_equal_similarity_is_ordered_by_clause_number() -> None:
    """As numbers: clause 9 is before clause 10, although "10" is before "9"."""
    dense = retriever({TERM: (1.0, 0.0), AMOUNT: (1.0, 0.0)}, {QUESTION: (1.0, 0.0)})

    assert dense.retrieve(QUESTION) == (AMOUNT, TERM)


def test_a_difference_after_the_ninth_decimal_is_a_tie() -> None:
    # Cosines 1 - 5e-13 and 1: only the rounding makes them equal.
    dense = retriever({AMOUNT: (1.0, 1e-6), TERM: (1.0, 0.0)}, {QUESTION: (1.0, 0.0)})

    assert dense.ranking(QUESTION) == [(AMOUNT, 1.0), (TERM, 1.0)]


def test_a_difference_in_the_ninth_decimal_is_not_a_tie() -> None:
    dense = retriever({AMOUNT: (1.0, 6.32e-5), TERM: (1.0, 0.0)}, {QUESTION: (1.0, 0.0)})

    assert dense.ranking(QUESTION) == [(TERM, 1.0), (AMOUNT, 0.999999998)]


def test_a_clause_is_embedded_once_and_so_is_each_question() -> None:
    clauses = FakeEmbedder()
    questions = FakeEmbedder()
    dense = DenseRetriever((CAP, TERM), clauses, questions, LIMIT)
    assert questions.texts == []

    dense.retrieve(QUESTION)
    dense.retrieve("¿Y el plazo?")

    assert clauses.texts == ["Tope El tope es 40%.", "Plazo El plazo es de 36 meses."]
    assert questions.texts == [QUESTION, "¿Y el plazo?"]


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_a_number_that_is_not_finite_is_refused(number: float) -> None:
    """Compared with anything, NaN is false: it would leave the ranking in any order."""
    with pytest.raises(ValueError, match="no direction"):
        ExactCosineIndex({"a": (1.0, number)})
    with pytest.raises(ValueError, match="no direction"):
        ExactCosineIndex({"a": (1.0, 0.0)}).nearest((1.0, number), 1)


def test_another_question_ranks_another_clause_first() -> None:
    dense = retriever(
        {CAP: (1.0, 0.0), TERM: (0.0, 1.0)}, {QUESTION: (4.0, 3.0), "¿Y el plazo?": (3.0, 4.0)}
    )

    assert dense.ranking(QUESTION) == [(CAP, 0.8), (TERM, 0.6)]
    assert dense.ranking("¿Y el plazo?") == [(TERM, 0.8), (CAP, 0.6)]


def test_a_longer_vector_is_not_a_closer_one() -> None:
    dense = retriever({CAP: (30.0, 40.0), TERM: (0.4, 0.3)}, {QUESTION: (2.0, 0.0)})

    assert dense.ranking(QUESTION) == [(TERM, 0.8), (CAP, 0.6)]


def test_an_opposite_clause_is_still_in_the_ranking_and_is_the_last_one() -> None:
    dense = retriever(
        {CAP: (-1.0, 0.0), AMOUNT: (0.0, 1.0), TERM: (1.0, 0.0)}, {QUESTION: (1.0, 0.0)}
    )

    assert dense.ranking(QUESTION) == [(TERM, 1.0), (AMOUNT, 0.0), (CAP, -1.0)]


def test_the_ranking_is_complete_and_only_the_first_passages_are_retrieved() -> None:
    clauses = {Passage(n, "Plazo", f"Plazo {n}."): (float(n), 1.0) for n in range(1, 8)}
    dense = retriever(clauses, {QUESTION: (1.0, 0.0)})

    assert [passage.number for passage, _ in dense.ranking(QUESTION)] == [7, 6, 5, 4, 3, 2, 1]
    assert [passage.number for passage in dense.retrieve(QUESTION)] == [7, 6, 5, 4, 3]


def test_a_document_shorter_than_the_limit_is_returned_once() -> None:
    dense = retriever({TERM: (1.0, 1.0), CAP: (1.0, 0.0)}, {QUESTION: (1.0, 0.0)})

    assert dense.retrieve(QUESTION) == (CAP, TERM)
    assert retriever({}, {QUESTION: (1.0, 0.0)}).retrieve(QUESTION) == ()


def test_another_index_can_be_used_and_its_ties_are_ordered_too() -> None:
    class ReversedIndex:
        """Another VectorIndex: gives every id as equally close, the last one first."""

        def __init__(self, vectors: Mapping[str, Sequence[float]]) -> None:
            self._ids = list(vectors)

        def nearest(self, vector: Sequence[float], limit: int) -> list[tuple[str, float]]:
            return [(id_, 0.5) for id_ in reversed(self._ids)][:limit]

    dense = DenseRetriever(
        (CAP, AMOUNT, TERM), FakeEmbedder(), FakeEmbedder(), LIMIT, index_of=ReversedIndex
    )

    assert dense.ranking(QUESTION) == [(CAP, 0.5), (AMOUNT, 0.5), (TERM, 0.5)]
