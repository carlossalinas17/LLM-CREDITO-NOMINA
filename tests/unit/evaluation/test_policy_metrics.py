"""hit@5: how many answerable questions have an accepted clause among the retrieved ones."""

from collections.abc import Sequence

import pytest

from app.core.policy_document import Passage
from eval.metrics import Share
from eval.policy_metrics import accepted_rank, clause_retrieved
from eval.policy_questions import PolicyQuestion, QuestionKind


def question(kind: QuestionKind, *accepted: int) -> PolicyQuestion:
    return PolicyQuestion(id="Q", text="¿?", kind=kind, accepted_clauses=accepted)


def clauses(*numbers: int) -> Sequence[Passage]:
    return [Passage(number, "Cláusula", "Texto.") for number in numbers]


CLOSE = question(QuestionKind.CLOSE_WORDING, 3)


@pytest.mark.parametrize(
    ("retrieved", "hits"),
    [((3, 1, 2), 1), ((1, 2, 4, 5, 3), 1), ((1, 2), 0), ((13, 30), 0), ((), 0)],
)
def test_an_accepted_clause_counts_in_any_position(retrieved: tuple[int, ...], hits: int) -> None:
    assert clause_retrieved([(CLOSE, clauses(*retrieved))]) == Share(hits, 1)


def test_one_of_several_accepted_clauses_is_enough_and_counts_once() -> None:
    several = question(QuestionKind.PARAPHRASED, 3, 8)

    assert clause_retrieved([(several, clauses(8, 1)), (several, clauses(3, 8))]) == Share(2, 2)


def test_only_the_answerable_questions_are_counted() -> None:
    retrieved = [
        (CLOSE, clauses(3)),
        (question(QuestionKind.PARAPHRASED, 4), clauses(3)),
        (question(QuestionKind.RELATED_TOPIC), clauses(3)),
        (question(QuestionKind.UNRELATED_TOPIC), clauses()),
        (question(QuestionKind.CALCULATION), clauses(3)),
    ]

    assert clause_retrieved(retrieved) == Share(1, 2)


@pytest.mark.parametrize(
    ("ranking", "rank"),
    [((3, 1, 2), 1), ((1, 2, 4, 5, 9, 3), 6), ((1, 2), None), ((13, 30), None), ((), None)],
)
def test_the_rank_is_the_position_of_the_accepted_clause(
    ranking: tuple[int, ...], rank: int | None
) -> None:
    assert accepted_rank(CLOSE, clauses(*ranking)) == rank


def test_the_rank_of_several_accepted_clauses_is_the_best_one() -> None:
    several = question(QuestionKind.PARAPHRASED, 3, 8)

    assert accepted_rank(several, clauses(1, 8, 3)) == 2
    assert accepted_rank(several, clauses(3, 1, 8)) == 1
