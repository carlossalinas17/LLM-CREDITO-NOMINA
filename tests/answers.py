"""Recordings of answers that no model gave, in a temporary copy of the data.

They go through the same writer as the real ones, so a replay finds them by the message that is
sent.
"""

from pathlib import Path

from app.composition import answer_store, policy_retriever
from app.core.answer_question import passages_to_send
from app.core.policy_answer import AnswerDraft, DraftCitation
from app.core.receipt import ExtractionMeta
from app.infrastructure.answer_schema import ANSWER_PROMPT_VERSION
from app.infrastructure.replay_answer_writer import RecordingAnswerWriter
from app.settings import DATA_DIR
from tests.fakes import FakeAnswerWriter

META = ExtractionMeta("claude-haiku-5-5", ANSWER_PROMPT_VERSION, 900, 300, 1_200)


def record_answer(
    data_dir: Path, question: str, answer: str | None, *citations: DraftCitation
) -> None:
    """Replace what is recorded for a question that has a committed vector."""
    assert data_dir != DATA_DIR  # the published recordings are never written by a test
    writer = FakeAnswerWriter(AnswerDraft(answer, citations, META))
    recorder = RecordingAnswerWriter(writer, answer_store(data_dir), "test")
    recorder.write(question, passages_to_send(policy_retriever(data_dir), question))
