"""Record the real answer to every policy question of one set, once.

The frozen questions and the trial ones have their own files, so a trial never reaches the
published one. As for the receipts, a run continues the earlier ones, and a recorded rejection is
a result too.
"""

from pathlib import Path

from app.core.answer_question import passages_to_send
from app.core.policy_document import Passage
from app.core.ports import AnswerWriter
from app.infrastructure.replay_extractor import RecordingMissing
from app.infrastructure.spend_guard import SpendStopped
from eval.policy_questions import (
    QuestionFailed,
    TrialQuestion,
    load_questions,
    load_trial_questions,
)
from eval.policy_vectors import require_current_vectors
from eval.wiring import (
    Approval,
    answer_store,
    live_answer_writer,
    policy_retriever,
    replay_answer_writer,
    trial_answer_store,
    vector_store,
)


def record_questions(data_dir: Path, approval: Approval, trials: bool) -> tuple[int, int]:
    """Return how many questions were recorded now and how many already were.

    Everything that can be wrong without a call is checked before the first one. The first failed
    call stops the run, and what was recorded before it is kept.
    """
    store = trial_answer_store(data_dir) if trials else answer_store(data_dir)
    recorded = replay_answer_writer(store, approval.provider)
    # Both sets are validated, whichever is asked: a trial question must not be a frozen one.
    frozen, trial = load_questions(data_dir), load_trial_questions(data_dir)
    require_current_vectors(data_dir, vector_store(data_dir))

    # The writers are used without the use case, which would hide why the guard stopped the run.
    retriever = policy_retriever(data_dir)
    questions = trial if trials else frozen
    sent = [(question, passages_to_send(retriever, question.text)) for question in questions]
    pending = [asked for asked in sent if not _has(recorded, *asked)]
    writer = live_answer_writer(data_dir, store, approval)
    for question, passages in pending:
        _record(writer, question, passages)
    return len(pending), len(sent) - len(pending)


def _has(recorded: AnswerWriter, question: TrialQuestion, passages: tuple[Passage, ...]) -> bool:
    try:
        recorded.write(question.text, passages)
    except RecordingMissing:
        return False
    return True


def _record(writer: AnswerWriter, question: TrialQuestion, passages: tuple[Passage, ...]) -> None:
    try:
        writer.write(question.text, passages)
        return
    except SpendStopped:  # it says nothing about this question
        raise
    except Exception as error:
        error_type = type(error).__name__
    # Raised outside the except block, so the original error is not chained to this one.
    raise QuestionFailed(question.id, error_type)
