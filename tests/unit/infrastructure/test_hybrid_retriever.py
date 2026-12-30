"""The fusion of two rankings, with sums written by hand. Nothing here is measured."""

from fractions import Fraction

import pytest

from app.core.policy_document import Passage
from app.infrastructure.bm25_retriever import Bm25Retriever
from app.infrastructure.dense_retriever import DenseRetriever, embedded_text
from app.infrastructure.hybrid_retriever import RRF_CONSTANT, HybridRetriever, fused
from app.settings import PASSAGES_SENT
from tests.fakes import FakeEmbedder

QUESTION = "¿Cuánto me prestan?"

FIRST, SECOND, THIRD, FOURTH, FIFTH = (Fraction(1, 60 + position) for position in range(1, 6))


def clause(number: int) -> Passage:
    return Passage(number, "Cláusula", f"Texto {number}.")


def clauses(numbers: list[int]) -> list[Passage]:
    return [clause(number) for number in numbers]


class FixedRanking:
    """A PassageRanker that gives the same clauses for every question."""

    def __init__(self, numbers: list[int]) -> None:
        self._numbers = numbers

    def ranking(self, question: str) -> list[tuple[Passage, float]]:
        # The scores are not on the scale of the other ranking, and the fusion ignores them.
        return [(clause(number), 1000.0 - place) for place, number in enumerate(self._numbers)]


def hybrid(lexical: list[int], embeddings: list[int]) -> HybridRetriever:
    return HybridRetriever((FixedRanking(lexical), FixedRanking(embeddings)), PASSAGES_SENT)


# Lexical ranking, embeddings ranking, the sum of every clause in order. The first 5 are sent.
CASES = [
    pytest.param(
        [1, 2, 3, 4, 5],
        [9, 1, 2, 3, 4],
        [
            (1, FIRST + SECOND),
            (2, SECOND + THIRD),
            (3, THIRD + FOURTH),
            (4, FOURTH + FIFTH),
            (9, FIRST),
            (5, FIFTH),
        ],
        id="a clause only in the embeddings ranking displaces the last lexical one",
    ),
    pytest.param(
        [7, 3],
        [8, 3, 10, 11, 12],
        [(3, 2 * SECOND), (7, FIRST), (8, FIRST), (10, THIRD), (11, FOURTH), (12, FIFTH)],
        id="a clause in both rankings is before the first of each",
    ),
    pytest.param(
        [],
        [4, 2, 9, 1, 6],
        [(4, FIRST), (2, SECOND), (9, THIRD), (1, FOURTH), (6, FIFTH)],
        id="without a lexical ranking the order is the one of the embeddings",
    ),
    pytest.param(
        [7, 3],
        [3, 7],
        [(3, FIRST + SECOND), (7, FIRST + SECOND)],
        id="a tie goes to the lower clause number",
    ),
    pytest.param(
        [1, 2, 3, 4, 5, 6],
        [6, 7, 8, 9, 10],
        [
            (1, FIRST),
            (6, FIRST),
            (2, SECOND),
            (7, SECOND),
            (3, THIRD),
            (8, THIRD),
            (4, FOURTH),
            (9, FOURTH),
            (5, FIFTH),
            (10, FIFTH),
        ],
        id="position 6 adds nothing",
    ),
    pytest.param(
        [1, 3, 4, 5, 6, 7, 8, 9, 10, 11],
        [2, 7, 8, 9, 10, 11, 1, 3, 4, 5, 6],
        [
            (1, FIRST),
            (2, FIRST),
            (3, SECOND),
            (7, SECOND),
            (4, THIRD),
            (8, THIRD),
            (5, FOURTH),
            (9, FOURTH),
            (6, FIFTH),
            (10, FIFTH),
        ],
        id="a clause without a shared word is sent when ten clauses have one",
    ),
    pytest.param(
        [1, 2, 3, 4, 20],
        [6, 7, 8, 9, 20],
        [
            (20, Fraction(2, 65)),
            (1, FIRST),
            (6, FIRST),
            (2, SECOND),
            (7, SECOND),
            (3, THIRD),
            (8, THIRD),
            (4, FOURTH),
            (9, FOURTH),
        ],
        id="the last position of both rankings is before the first of one",
    ),
    pytest.param(
        [4, 9],
        [1, 2, 3, 5, 6],
        [
            (1, FIRST),
            (4, FIRST),
            (2, SECOND),
            (9, SECOND),
            (3, THIRD),
            (5, FOURTH),
            (6, FIFTH),
        ],
        id="a lexical ranking of two clauses",
    ),
    pytest.param(
        [2, 1],
        [1, 2, 3],
        [(1, FIRST + SECOND), (2, FIRST + SECOND), (3, THIRD)],
        id="a document of three clauses is returned whole",
    ),
]


@pytest.mark.parametrize(("lexical", "embeddings", "sums"), CASES)
def test_the_sums_and_the_passages_are_the_ones_computed_by_hand(
    lexical: list[int], embeddings: list[int], sums: list[tuple[int, Fraction]]
) -> None:
    expected = [(clause(number), score) for number, score in sums]

    assert fused([clauses(lexical), clauses(embeddings)], PASSAGES_SENT) == expected
    assert hybrid(lexical, embeddings).retrieve(QUESTION) == tuple(
        passage for passage, _ in expected[:5]
    )


def test_the_values_of_the_fusion_are_the_ones_fixed_before_measuring() -> None:
    assert RRF_CONSTANT == 60
    assert PASSAGES_SENT == 5


def test_a_question_without_shared_words_gets_the_order_of_the_embeddings() -> None:
    """With the two real rankings: BM25 finds nothing."""
    document = clauses([1, 2, 3])
    vectors = {
        embedded_text(document[0]): (0.0, 1.0),
        embedded_text(document[1]): (1.0, 0.0),
        embedded_text(document[2]): (1.0, 1.0),
    }
    lexical = Bm25Retriever(document, PASSAGES_SENT)
    dense = DenseRetriever(
        document, FakeEmbedder(vectors), FakeEmbedder({QUESTION: (1.0, 0.0)}), PASSAGES_SENT
    )
    assert lexical.ranking(QUESTION) == []

    retrieved = HybridRetriever((lexical, dense), PASSAGES_SENT).retrieve(QUESTION)

    assert [passage.number for passage in retrieved] == [2, 3, 1]


def test_the_clauses_after_the_fifth_position_change_nothing() -> None:
    short = hybrid([1, 2, 3, 4, 5], [9, 1, 2, 3, 4])
    # Clause 5 is sixth in the embeddings ranking, clause 9 in the lexical one, and 8 in both.
    long = hybrid([1, 2, 3, 4, 5, 9, 8, 7], [9, 1, 2, 3, 4, 5, 8, 6])

    assert long.ranking(QUESTION) == short.ranking(QUESTION)
    assert [passage.number for passage, _ in long.ranking(QUESTION)] == [1, 2, 3, 4, 9, 5]


@pytest.mark.parametrize(("lexical", "embeddings"), [case.values[:2] for case in CASES])
def test_both_rankings_weigh_the_same(lexical: list[int], embeddings: list[int]) -> None:
    assert hybrid(embeddings, lexical).ranking(QUESTION) == hybrid(lexical, embeddings).ranking(
        QUESTION
    )


def test_the_scores_are_exact_when_fused_and_floats_only_in_the_ranking() -> None:
    exact = fused([clauses([7, 3]), clauses([8, 3])], PASSAGES_SENT)

    assert exact == [(clause(3), Fraction(1, 31)), (clause(7), FIRST), (clause(8), FIRST)]
    assert {type(score) for _, score in exact} == {Fraction}
    ranking = hybrid([7, 3], [8, 3]).ranking(QUESTION)
    assert ranking == [(clause(3), 1 / 31), (clause(7), 1 / 61), (clause(8), 1 / 61)]
    assert {type(score) for _, score in ranking} == {float}
