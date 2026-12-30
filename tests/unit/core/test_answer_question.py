"""The use case: from a question about the policy to one of its three outcomes."""

import hashlib
from collections.abc import Sequence

import pytest

from app.core.answer_question import (
    AnswerFailed,
    AnswerPolicyQuestion,
    PolicyAnswer,
    passages_to_send,
)
from app.core.policy_answer import (
    AnswerDraft,
    Answered,
    AnswerWithheld,
    Citation,
    DraftCitation,
    NotInPolicy,
    NotInPolicyCause,
    WithheldAnswerReason,
)
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from tests.fakes import FakeAnswerWriter, FakePassageRetriever

QUESTION = "¿Cuál es el plazo máximo?"
QUESTION_ID = hashlib.sha256(QUESTION.encode()).hexdigest()
META = ExtractionMeta("fake-model", "policy-answer-test", 900, 60, 1_200)
CAP = Passage(8, "Tope", "El tope de descuento es 40% del neto a pagar.")
TERM = Passage(16, "Plazo", "El plazo máximo del crédito es de 36 meses.")
CAP_QUOTE = "El tope de descuento es 40%"
TERM_QUOTE = "El plazo máximo del crédito es de 36 meses."
VERIFIED = AnswerDraft(
    "Es de 36 meses, con un tope de 40%.",
    (DraftCitation("16", TERM_QUOTE), DraftCitation("8", CAP_QUOTE)),
    META,
)


def answer_with(result: AnswerDraft | AnswerRejected) -> PolicyAnswer:
    use_case = AnswerPolicyQuestion(FakePassageRetriever(TERM, CAP), FakeAnswerWriter(result))
    return use_case.execute(QUESTION)


def test_nothing_retrieved_is_not_in_the_policy_and_the_llm_is_not_called() -> None:
    use_case = AnswerPolicyQuestion(FakePassageRetriever(), FakeAnswerWriter(None))

    assert use_case.execute(QUESTION) == PolicyAnswer(
        QUESTION_ID, (), NotInPolicy(NotInPolicyCause.NOTHING_RETRIEVED), meta=None
    )


def test_the_writer_gets_the_question_and_the_passages_in_clause_order() -> None:
    retriever = FakePassageRetriever(TERM, CAP)  # best first
    writer = FakeAnswerWriter(VERIFIED)

    AnswerPolicyQuestion(retriever, writer).execute(QUESTION)

    assert retriever.questions == [QUESTION]
    assert writer.requests == [(QUESTION, (CAP, TERM))]


@pytest.mark.parametrize(
    ("best_first", "sent"), [((TERM, CAP), (CAP, TERM)), ((CAP, TERM), (CAP, TERM)), ((), ())]
)
def test_the_passages_to_send_do_not_depend_on_their_rank(
    best_first: tuple[Passage, ...], sent: tuple[Passage, ...]
) -> None:
    assert passages_to_send(FakePassageRetriever(*best_first), QUESTION) == sent


def test_a_verified_answer_comes_with_the_passages_sent_and_the_cost() -> None:
    assert answer_with(VERIFIED) == PolicyAnswer(
        QUESTION_ID,
        (CAP, TERM),
        Answered(
            "Es de 36 meses, con un tope de 40%.",
            (Citation(TERM, TERM_QUOTE), Citation(CAP, CAP_QUOTE)),
        ),
        META,
    )


def test_a_null_answer_keeps_its_cost() -> None:
    assert answer_with(AnswerDraft(None, (), META)) == PolicyAnswer(
        QUESTION_ID, (CAP, TERM), NotInPolicy(NotInPolicyCause.NO_ANSWER_FOUND), META
    )


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (AnswerRejected(RejectionCode.EXTRA_FIELD, META), WithheldAnswerReason.INVALID_RESPONSE),
        (AnswerDraft("Se aprueba.", (), META), WithheldAnswerReason.NO_CITATION),
        (
            AnswerDraft("Se aprueba.", (DraftCitation("3", "se aprueba el crédito hoy"),), META),
            WithheldAnswerReason.UNKNOWN_PASSAGE,
        ),
    ],
)
def test_a_withheld_answer_keeps_its_cost_but_not_what_the_model_wrote(
    result: AnswerDraft | AnswerRejected, reason: WithheldAnswerReason
) -> None:
    answer = answer_with(result)

    assert answer == PolicyAnswer(QUESTION_ID, (CAP, TERM), AnswerWithheld(reason), META)
    assert "aprueba" not in repr(answer)


class WithoutResponse:
    """A retriever or a writer whose call ends without a response."""

    def retrieve(self, question: str) -> Sequence[Passage]:
        raise TimeoutError(question)

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft:
        raise TimeoutError(question)


@pytest.mark.parametrize("step", ["retriever", "writer"])
def test_a_call_without_a_response_is_an_error_and_not_an_outcome(step: str) -> None:
    use_case = AnswerPolicyQuestion(
        WithoutResponse() if step == "retriever" else FakePassageRetriever(TERM),
        WithoutResponse() if step == "writer" else FakeAnswerWriter(VERIFIED),
    )

    with pytest.raises(AnswerFailed) as failure:
        use_case.execute(QUESTION)

    assert str(failure.value) == f"question {QUESTION_ID} failed: TimeoutError"
    assert failure.value.error_type == "TimeoutError"
    # The original error, with its message, is not reachable from the one raised.
    assert failure.value.__context__ is None


def test_a_question_that_is_not_valid_unicode_still_has_an_id() -> None:
    """Such text can come from JSON or from a command line. Its error would repeat the question."""
    question = "plazo \ud800"
    use_case = AnswerPolicyQuestion(FakePassageRetriever(), FakeAnswerWriter(None))

    question_id = use_case.execute(question).question_id

    assert question_id == hashlib.sha256(b"plazo \xed\xa0\x80").hexdigest()
