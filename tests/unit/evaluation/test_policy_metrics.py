"""What is counted about the answers: the clause retrieved, the four scores and the citations."""

from collections.abc import Sequence
from decimal import Decimal

import pytest

from app.core.answer_question import AnswerPolicyQuestion
from app.core.policy_answer import AnswerDraft, Answered, AnswerWithheld, DraftCitation
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.spend_guard import TokenPrice
from eval.corpus.build import DATA_DIR
from eval.metrics import Cost, Latency, Share
from eval.policy_metrics import (
    EvaluatedAnswer,
    PolicyMetrics,
    RetrieverHits,
    Score,
    accepted_rank,
    clause_retrieved,
    compute_policy_metrics,
    retriever_hits,
    score,
)
from eval.policy_questions import PolicyQuestion, QuestionKind, load_questions
from eval.wiring import policy_retrievers
from tests.fakes import FakeAnswerWriter, FakePassageRetriever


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


# The answers. Each one goes through the real checks: only the draft of the model is invented.

CAP = Passage(8, "Tope de descuento", "El tope de descuento es 40% del neto a pagar.")
TERM = Passage(16, "Plazo del crédito", "El plazo máximo del crédito es de 36 meses.")
CAP_QUOTE = DraftCitation("8", "El tope de descuento es 40% del neto")
TERM_QUOTE = DraftCitation("16", "El plazo máximo del crédito es de 36 meses.")
INVENTED = DraftCitation("8", "El tope de descuento es la mitad del neto")
NOT_SENT = DraftCitation("3", "El tope de descuento es 40% del neto")

CAP_QUESTION = PolicyQuestion(
    id="Q01",
    text="¿Cuál es el tope?",
    kind=QuestionKind.CLOSE_WORDING,
    accepted_clauses=(8,),
    facts=(("40%", "cuarenta por ciento"),),
)
UNANSWERABLE = question(QuestionKind.RELATED_TOPIC)
CALCULATION = question(QuestionKind.CALCULATION)

HITS = RetrieverHits(bm25=Share(1, 2), embeddings=Share(2, 2), hybrid=Share(2, 2))
# USD 1 and USD 5 per million tokens.
PRICES = {"model": TokenPrice(input=1_000_000, output=5_000_000)}


def meta(latency_ms: int = 700) -> ExtractionMeta:
    return ExtractionMeta("model", "policy-answer-v1", 1_000, 100, latency_ms)


def draft(answer: str | None, *citations: DraftCitation, latency_ms: int = 700) -> AnswerDraft:
    return AnswerDraft(answer, citations, meta(latency_ms))


def evaluated(
    asked: PolicyQuestion, returned: AnswerDraft | AnswerRejected | None
) -> EvaluatedAnswer:
    """Without a response, nothing is retrieved and the writer fails the test if it is called."""
    retriever = FakePassageRetriever(CAP, TERM) if returned else FakePassageRetriever()
    answer = AnswerPolicyQuestion(retriever, FakeAnswerWriter(returned)).execute(asked.text)
    return EvaluatedAnswer(asked, answer, returned)


def measure(*answers: EvaluatedAnswer) -> PolicyMetrics:
    return compute_policy_metrics(answers, HITS, PRICES)


def test_the_three_retrievers_have_one_count_each_over_the_answerable_questions() -> None:
    hits = retriever_hits(load_questions(DATA_DIR), policy_retrievers(DATA_DIR))

    assert {hits.bm25.total, hits.embeddings.total, hits.hybrid.total} == {14}
    assert hits.bm25.count == 10  # measured in R3, before the embeddings existed
    assert measure(evaluated(CAP_QUESTION, draft(None))).hits == HITS


def test_a_shown_answer_with_its_facts_and_an_accepted_clause_is_correct() -> None:
    answer = evaluated(CAP_QUESTION, draft("Es 40% del neto.", CAP_QUOTE))

    assert score(answer) is Score.CORRECT


def test_one_accepted_clause_is_enough_among_several_citations() -> None:
    answer = evaluated(CAP_QUESTION, draft("Es 40% del neto.", TERM_QUOTE, CAP_QUOTE))

    assert score(answer) is Score.CORRECT


def test_a_real_quote_with_a_wrong_answer_is_wrong_and_shown() -> None:
    answer = evaluated(CAP_QUESTION, draft("El tope depende del neto.", CAP_QUOTE))

    assert isinstance(answer.answer.outcome, Answered)
    assert score(answer) is Score.WRONG_AND_SHOWN


def test_every_required_fact_is_needed() -> None:
    both = CAP_QUESTION.model_copy(update={"facts": (("40%",), ("neto",))})

    assert score(evaluated(both, draft("Es 40%.", CAP_QUOTE))) is Score.WRONG_AND_SHOWN
    assert score(evaluated(both, draft("Es 40% del NETO.", CAP_QUOTE))) is Score.CORRECT


def test_the_right_fact_from_an_unaccepted_clause_is_wrong_and_shown() -> None:
    other = CAP_QUESTION.model_copy(update={"accepted_clauses": (9, 14)})
    answer = evaluated(other, draft("Es 40% del neto.", CAP_QUOTE))

    assert isinstance(answer.answer.outcome, Answered)
    assert score(answer) is Score.WRONG_AND_SHOWN


def test_a_fact_inside_a_longer_number_is_missing() -> None:
    cap = Passage(8, "Tope de descuento", "El tope de descuento es 140% del neto.")
    returned = draft("Es 140% del neto.", DraftCitation("8", cap.text))
    use_case = AnswerPolicyQuestion(FakePassageRetriever(cap), FakeAnswerWriter(returned))
    answer = EvaluatedAnswer(CAP_QUESTION, use_case.execute(CAP_QUESTION.text), returned)

    assert isinstance(answer.answer.outcome, Answered)
    assert score(answer) is Score.WRONG_AND_SHOWN


@pytest.mark.parametrize("asked", [UNANSWERABLE, CALCULATION], ids=lambda asked: asked.kind)
def test_an_answer_that_was_not_expected_is_wrong_and_shown(asked: PolicyQuestion) -> None:
    assert score(evaluated(asked, draft("Es 40%.", CAP_QUOTE))) is Score.WRONG_AND_SHOWN


@pytest.mark.parametrize(
    "returned",
    [
        pytest.param(None, id="nothing retrieved"),
        pytest.param(draft(None), id="null answer"),
        pytest.param(draft("Es 40%.", INVENTED), id="withheld"),
        pytest.param(AnswerRejected(RejectionCode.INCOMPLETE, meta()), id="rejected"),
    ],
)
def test_no_answer_shown_is_right_only_when_none_was_expected(
    returned: AnswerDraft | AnswerRejected | None,
) -> None:
    assert score(evaluated(CAP_QUESTION, returned)) is Score.NOT_ANSWERED
    assert score(evaluated(UNANSWERABLE, returned)) is Score.CORRECTLY_NOT_ANSWERED
    assert score(evaluated(CALCULATION, returned)) is Score.CORRECTLY_NOT_ANSWERED


def test_every_question_is_counted_once_and_each_count_has_its_total() -> None:
    metrics = measure(
        evaluated(CAP_QUESTION, draft("Es 40%.", CAP_QUOTE)),
        evaluated(CAP_QUESTION, draft("Es 40%.", CAP_QUOTE)),
        evaluated(CAP_QUESTION, draft("El tope depende.", CAP_QUOTE)),
        evaluated(CAP_QUESTION, draft(None)),
        evaluated(UNANSWERABLE, draft(None)),
        evaluated(CALCULATION, draft("Es 40%.", CAP_QUOTE)),
    )

    assert metrics.correct == Share(2, 4)
    assert metrics.not_answered == Share(1, 4)
    assert metrics.correctly_not_answered == Share(1, 2)
    assert metrics.wrong_and_shown == Share(2, 6)


def test_a_citation_is_measured_before_the_check_that_withholds_its_answer() -> None:
    invalid = evaluated(CAP_QUESTION, draft("Es 40%.", INVENTED))

    metrics = measure(evaluated(CAP_QUESTION, draft("Es 40%.", CAP_QUOTE)), invalid)

    assert metrics.valid_citations == Share(1, 2)
    assert isinstance(invalid.answer.outcome, AnswerWithheld)


def test_every_citation_of_an_answer_is_counted_on_its_own() -> None:
    metrics = measure(evaluated(CAP_QUESTION, draft("Es 40%.", CAP_QUOTE, NOT_SENT, TERM_QUOTE)))

    assert metrics.valid_citations == Share(2, 3)


def test_only_the_citations_that_came_with_an_answer_are_counted() -> None:
    metrics = measure(
        evaluated(CAP_QUESTION, draft(None, INVENTED)),
        evaluated(CAP_QUESTION, AnswerRejected(RejectionCode.INCOMPLETE, meta())),
        evaluated(CAP_QUESTION, None),
        evaluated(CAP_QUESTION, draft("Es 40%.", CAP_QUOTE)),
    )

    assert metrics.valid_citations == Share(1, 1)


def test_cost_and_latency_cover_every_call_whatever_its_outcome() -> None:
    metrics = measure(
        evaluated(CAP_QUESTION, draft("Es 40%.", CAP_QUOTE, latency_ms=500)),
        evaluated(UNANSWERABLE, draft(None, latency_ms=900)),
        evaluated(CAP_QUESTION, AnswerRejected(RejectionCode.INCOMPLETE, meta(1_300))),
        evaluated(UNANSWERABLE, None),  # no call, so it is not averaged as zero
    )

    assert metrics.cost == Cost(Decimal("0.0045"), calls=3)
    assert metrics.latency == Latency(p50_ms=900, p95_ms=1_300)
