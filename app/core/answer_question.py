"""The use case: retrieve clauses for a question, have an answer written, and check it.

The LLM only writes a draft. What the analyst sees is decided by the checks.
"""

import hashlib
import logging
from dataclasses import dataclass

from app.core.citation_check import review_draft
from app.core.policy_answer import (
    AnswerDraft,
    Answered,
    NotInPolicy,
    NotInPolicyCause,
    PolicyOutcome,
)
from app.core.policy_document import Passage
from app.core.ports import AnswerWriter, PassageRetriever
from app.core.receipt import ExtractionMeta

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PolicyAnswer:
    """Everything the analyst sees. What the model wrote is here only if it passed the checks."""

    question_id: str  # SHA-256 of the question, which may hold personal data
    passages: tuple[Passage, ...]  # as sent to the LLM
    outcome: PolicyOutcome
    meta: ExtractionMeta | None  # None: the LLM was not called


class AnswerFailed(Exception):
    """An unexpected error, reduced to what may be shown: the question id and the error type."""

    def __init__(self, question_id: str, error_type: str) -> None:
        super().__init__(f"question {question_id} failed: {error_type}")
        self.error_type = error_type


def passages_to_send(retriever: PassageRetriever, question: str) -> tuple[Passage, ...]:
    """Retrieve in clause order: a change of rank alone must not change the message that is sent,
    nor make its recording useless."""
    return tuple(sorted(retriever.retrieve(question), key=lambda passage: passage.number))


class AnswerPolicyQuestion:
    def __init__(self, retriever: PassageRetriever, writer: AnswerWriter) -> None:
        self._retriever = retriever
        self._writer = writer

    def execute(self, question: str) -> PolicyAnswer:
        """Answer one question.

        Any unexpected error, such as a call without a response, is logged and raised as
        AnswerFailed: it is never an outcome.
        """
        # "surrogatepass": text that is not valid Unicode still gets an id instead of an error.
        question_id = hashlib.sha256(question.encode("utf-8", "surrogatepass")).hexdigest()
        try:
            return self._answer(question_id, question)
        except Exception as error:
            error_type = type(error).__name__
        # Raised outside the except block, so the original error is not chained to this one:
        # its message may repeat the question.
        _LOG.error("question %s failed: %s", question_id, error_type)
        raise AnswerFailed(question_id, error_type)

    def _answer(self, question_id: str, question: str) -> PolicyAnswer:
        sent = passages_to_send(self._retriever, question)
        if not sent:
            nothing = NotInPolicy(NotInPolicyCause.NOTHING_RETRIEVED)
            _log_outcome(question_id, nothing, passages=0, citations=0)
            return PolicyAnswer(question_id, (), nothing, meta=None)

        result = self._writer.write(question, sent)
        outcome = review_draft(result, sent)
        citations = len(result.citations) if isinstance(result, AnswerDraft) else 0
        _log_outcome(question_id, outcome, len(sent), citations)
        return PolicyAnswer(question_id, sent, outcome, result.meta)


def _log_outcome(question_id: str, outcome: PolicyOutcome, passages: int, citations: int) -> None:
    """Log codes and counts only. The citations are those of the draft, verified or not."""
    _LOG.info(
        "question %s: %s, passages=%d, citations=%d",
        question_id,
        _outcome_code(outcome),
        passages,
        citations,
    )


def _outcome_code(outcome: PolicyOutcome) -> str:
    if isinstance(outcome, Answered):
        return "answered"
    if isinstance(outcome, NotInPolicy):
        return f"not_in_policy:{outcome.cause}"
    return f"withheld:{outcome.reason}"
