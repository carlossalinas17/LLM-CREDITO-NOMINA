"""Score what the policy evaluation returned, by code and without another model as judge.

A wrong answer that was shown is the error that matters, so it has its own count.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.core.answer_question import PolicyAnswer
from app.core.citation_check import citation_problem
from app.core.policy_answer import AnswerDraft, Answered
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, PassageRetriever
from app.infrastructure.spend_guard import TokenPrice
from eval.metrics import Cost, Latency, Share, cost_of, latency_of
from eval.policy_facts import states
from eval.policy_questions import PolicyQuestion
from eval.wiring import PolicyRetrievers


@dataclass(frozen=True, slots=True)
class EvaluatedAnswer:
    """One question: what the analyst sees, and what the model returned before the checks."""

    question: PolicyQuestion
    answer: PolicyAnswer
    returned: AnswerDraft | AnswerRejected | None  # None: the model was not called


class Score(StrEnum):
    """Each question has exactly one, so the four counts add up to all the questions."""

    CORRECT = "correct"
    NOT_ANSWERED = "not_answered"  # the policy answers it, but no answer was shown
    CORRECTLY_NOT_ANSWERED = "correctly_not_answered"
    WRONG_AND_SHOWN = "wrong_and_shown"


@dataclass(frozen=True, slots=True)
class RetrieverHits:
    """hit@5 of each retriever over the same questions. Only the hybrid feeds the answers."""

    bm25: Share
    embeddings: Share
    hybrid: Share


@dataclass(frozen=True, slots=True)
class PolicyMetrics:
    """Every count comes with its total. Cost and latency cover the calls that were made."""

    hits: RetrieverHits
    correct: Share
    not_answered: Share
    correctly_not_answered: Share
    wrong_and_shown: Share
    valid_citations: Share  # before the check: after it, every citation shown is valid
    cost: Cost
    latency: Latency


def compute_policy_metrics(
    answers: Sequence[EvaluatedAnswer], hits: RetrieverHits, prices: Mapping[str, TokenPrice]
) -> PolicyMetrics:
    """Measure one run of the question set, which must have at least one model call."""
    scores = Counter(score(evaluated) for evaluated in answers)
    answerable = sum(evaluated.question.kind.is_answerable for evaluated in answers)
    calls = [evaluated.answer.meta for evaluated in answers if evaluated.answer.meta is not None]
    return PolicyMetrics(
        hits=hits,
        correct=Share(scores[Score.CORRECT], answerable),
        not_answered=Share(scores[Score.NOT_ANSWERED], answerable),
        correctly_not_answered=Share(
            scores[Score.CORRECTLY_NOT_ANSWERED], len(answers) - answerable
        ),
        wrong_and_shown=Share(scores[Score.WRONG_AND_SHOWN], len(answers)),
        valid_citations=_valid_citations(answers),
        cost=cost_of(calls, prices),
        latency=latency_of(calls),
    )


def score(evaluated: EvaluatedAnswer) -> Score:
    """A verified quote is not enough: the answer needs its facts and an accepted clause."""
    question, outcome = evaluated.question, evaluated.answer.outcome
    if not isinstance(outcome, Answered):
        answerable = question.kind.is_answerable
        return Score.NOT_ANSWERED if answerable else Score.CORRECTLY_NOT_ANSWERED
    # A question without an expected answer accepts no clause, so any answer to it is wrong.
    cites_accepted = any(
        citation.passage.number in question.accepted_clauses for citation in outcome.citations
    )
    if cites_accepted and all(states(outcome.text, variants) for variants in question.facts):
        return Score.CORRECT
    return Score.WRONG_AND_SHOWN


def _valid_citations(answers: Sequence[EvaluatedAnswer]) -> Share:
    """Count the citations that the model returned with an answer, shown or withheld."""
    valid = [
        citation_problem(citation, evaluated.answer.passages) is None
        for evaluated in answers
        if isinstance(evaluated.returned, AnswerDraft) and evaluated.returned.answer is not None
        for citation in evaluated.returned.citations
    ]
    return Share(sum(valid), len(valid))


def retriever_hits(
    questions: Sequence[PolicyQuestion], retrievers: PolicyRetrievers
) -> RetrieverHits:
    def hits(retriever: PassageRetriever) -> Share:
        return clause_retrieved(
            [(question, retriever.retrieve(question.text)) for question in questions]
        )

    return RetrieverHits(
        bm25=hits(retrievers.bm25),
        embeddings=hits(retrievers.embeddings),
        hybrid=hits(retrievers.hybrid),
    )


def clause_retrieved(retrieved: Sequence[tuple[PolicyQuestion, Sequence[Passage]]]) -> Share:
    """hit@5: an accepted clause is among the passages, out of the answerable questions."""
    hits = [
        any(passage.number in question.accepted_clauses for passage in passages)
        for question, passages in retrieved
        if question.kind.is_answerable
    ]
    return Share(sum(hits), len(hits))


def accepted_rank(question: PolicyQuestion, ranking: Sequence[Passage]) -> int | None:
    """Return the position of the first accepted clause, from 1, or nothing if there is none."""
    for position, passage in enumerate(ranking, start=1):
        if passage.number in question.accepted_clauses:
            return position
    return None
