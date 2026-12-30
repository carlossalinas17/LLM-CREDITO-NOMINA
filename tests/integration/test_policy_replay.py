"""Every frozen question is answered from the committed recordings alone.

Nothing here needs an account: the retrieval uses the committed vectors and the answers come from
`policy-answers.jsonl`, which the replay only reads. A change to what is sent to the model makes
a recording missing, and this test fails until a new approved run.
"""

import socket
import sys

import pytest

from app.core.answer_question import AnswerPolicyQuestion
from app.settings import Provider
from eval.corpus.build import DATA_DIR
from eval.policy_questions import load_questions
from eval.wiring import answer_store, policy_retriever, replay_answer_writer

_RECORDINGS = DATA_DIR / "recordings" / "policy-answers.jsonl"


@pytest.fixture(autouse=True)
def no_account(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_every_frozen_question_replays_from_the_committed_recordings() -> None:
    before = _RECORDINGS.read_bytes()
    writer = replay_answer_writer(answer_store(DATA_DIR), Provider.ANTHROPIC)
    use_case = AnswerPolicyQuestion(policy_retriever(DATA_DIR), writer)

    answers = [use_case.execute(question.text) for question in load_questions(DATA_DIR)]

    assert len(answers) == 20
    # Every question retrieves passages, so every answer comes from a recorded call.
    assert all(answer.meta is not None for answer in answers)
    assert _RECORDINGS.read_bytes() == before
    assert "fastembed" not in sys.modules
