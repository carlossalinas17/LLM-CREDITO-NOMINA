"""Score what the policy evaluation returned, by code and without another model as judge."""

from collections.abc import Sequence

from app.core.policy_document import Passage
from eval.metrics import Share
from eval.policy_questions import PolicyQuestion


def clause_retrieved(retrieved: Sequence[tuple[PolicyQuestion, Sequence[Passage]]]) -> Share:
    """hit@5: an accepted clause is among the passages, out of the answerable questions."""
    hits = [
        any(passage.number in question.accepted_clauses for passage in passages)
        for question, passages in retrieved
        if question.kind.is_answerable
    ]
    return Share(sum(hits), len(hits))
