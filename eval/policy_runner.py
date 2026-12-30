"""Ask every policy question and keep what the model returned beside what the analyst sees."""

from collections.abc import Iterable, Sequence

from app.core.answer_question import AnswerFailed, AnswerPolicyQuestion
from app.core.policy_answer import AnswerDraft
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, AnswerWriter, PassageRetriever
from eval.policy_metrics import EvaluatedAnswer
from eval.policy_questions import PolicyQuestion, QuestionFailed


class _ReturnedKept:
    """Keeps what another writer returned: the use case does not show what failed a check."""

    def __init__(self, writer: AnswerWriter) -> None:
        self.returned: AnswerDraft | AnswerRejected | None = None
        self._writer = writer

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft | AnswerRejected:
        self.returned = self._writer.write(question, passages)
        return self.returned


def evaluate_questions(
    questions: Iterable[PolicyQuestion], retriever: PassageRetriever, writer: AnswerWriter
) -> tuple[EvaluatedAnswer, ...]:
    """The first question that fails stops the run: a metric needs them all."""
    return tuple(_evaluate(question, retriever, writer) for question in questions)


def _evaluate(
    question: PolicyQuestion, retriever: PassageRetriever, writer: AnswerWriter
) -> EvaluatedAnswer:
    kept = _ReturnedKept(writer)
    try:
        answer = AnswerPolicyQuestion(retriever, kept).execute(question.text)
        return EvaluatedAnswer(question, answer, kept.returned)
    except AnswerFailed as error:
        error_type = error.error_type
    # Raised outside the except block, so the original error is not chained to this one.
    raise QuestionFailed(question.id, error_type)
