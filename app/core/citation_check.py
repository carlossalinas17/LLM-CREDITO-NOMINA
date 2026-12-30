"""The checks between what the model wrote and what the analyst sees.

They prove that each quote is printed in the passage it cites and that each number of the
answer is in a quote. They do not prove that a quote supports the answer, and they do not
cover numbers written in words.
"""

from collections.abc import Sequence

from app.core.evidence import NUMBER, normalized_text, prints
from app.core.policy_answer import (
    AnswerDraft,
    Answered,
    AnswerWithheld,
    Citation,
    DraftCitation,
    NotInPolicy,
    NotInPolicyCause,
    PolicyOutcome,
    WithheldAnswerReason,
)
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected

# A shorter quote, such as "40%", is printed in many places and says nothing about its topic.
MIN_QUOTE_WORDS = 4


def review_draft(result: AnswerDraft | AnswerRejected, sent: Sequence[Passage]) -> PolicyOutcome:
    """Apply the checks in order: the first one that applies decides the outcome.

    Each check covers every citation before the next one starts.
    """
    if isinstance(result, AnswerRejected):
        return AnswerWithheld(WithheldAnswerReason.INVALID_RESPONSE)
    if result.answer is None:
        return NotInPolicy(NotInPolicyCause.NO_ANSWER_FOUND)
    if not result.answer.strip():
        return AnswerWithheld(WithheldAnswerReason.INVALID_RESPONSE)
    if not result.citations:
        return AnswerWithheld(WithheldAnswerReason.NO_CITATION)

    problems = {citation_problem(citation, sent) for citation in result.citations}
    for reason in (WithheldAnswerReason.UNKNOWN_PASSAGE, WithheldAnswerReason.QUOTE_NOT_FOUND):
        if reason in problems:
            return AnswerWithheld(reason)

    if not _numbers_are_quoted(result.answer, result.citations):
        return AnswerWithheld(WithheldAnswerReason.UNSUPPORTED_NUMBER)

    passages = {passage.id: passage for passage in sent}
    return Answered(
        result.answer,
        tuple(
            Citation(passages[citation.passage_id], citation.quote) for citation in result.citations
        ),
    )


def citation_problem(
    citation: DraftCitation, sent: Sequence[Passage]
) -> WithheldAnswerReason | None:
    """Check one citation alone: its passage was sent, and it prints the whole quote."""
    cited = next((passage for passage in sent if passage.id == citation.passage_id), None)
    if cited is None:
        return WithheldAnswerReason.UNKNOWN_PASSAGE
    quote = normalized_text(citation.quote)
    if len(quote.split()) < MIN_QUOTE_WORDS or not prints(normalized_text(cited.text), quote):
        return WithheldAnswerReason.QUOTE_NOT_FOUND
    return None


def _numbers_are_quoted(answer: str, citations: Sequence[DraftCitation]) -> bool:
    return all(
        any(prints(citation.quote, number) for citation in citations)
        for number in NUMBER.findall(answer)
    )
