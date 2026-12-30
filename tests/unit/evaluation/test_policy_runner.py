"""The policy runner: it replays the committed recordings, and what a failure may show."""

import json
import shutil
import socket
from collections.abc import Sequence
from pathlib import Path

import pytest

from app.core.policy_answer import AnswerDraft, DraftCitation, NotInPolicy, NotInPolicyCause
from app.core.policy_document import Passage
from app.core.ports import AnswerWriter, PassageRetriever
from app.core.receipt import ExtractionMeta
from app.infrastructure.replay_answer_writer import AnswerRecordingStore, ReplayAnswerWriter
from app.settings import MODEL_PRICES, PASSAGES_SENT, Provider
from eval.corpus.build import DATA_DIR
from eval.metrics import Share
from eval.policy_metrics import RetrieverHits, Score, compute_policy_metrics, score
from eval.policy_questions import PolicyQuestion, QuestionFailed, QuestionKind, load_questions
from eval.policy_runner import evaluate_questions
from eval.policy_vectors import require_current_vectors
from eval.wiring import answer_store, policy_retriever, replay_answer_writer, vector_store
from tests.fakes import FakeAnswerWriter, FakePassageRetriever

CANARY = "ZUQX850230AB4"  # a synthetic RFC
CLAUSE = Passage(8, "Tope de descuento", "El tope de descuento es 40% del neto a pagar.")
CAP = PolicyQuestion(
    id="Q01",
    text=f"¿Cuál es el tope para {CANARY}?",
    kind=QuestionKind.CLOSE_WORDING,
    accepted_clauses=(8,),
    facts=(("40%",),),
)
OTHER = PolicyQuestion(id="Q19", text="¿Capital?", kind=QuestionKind.UNRELATED_TOPIC)
META = ExtractionMeta("claude-haiku-5-5", "policy-answer-v1", 1_400, 80, 700)
NO_HITS = RetrieverHits(Share(0, 14), Share(0, 14), Share(0, 14))


class FailingWriter:
    """Finds no answer, and loses the connection with one of the questions."""

    def __init__(self, fails_on: str) -> None:
        self._fails_on = fails_on

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft:
        if question == self._fails_on:
            raise ConnectionError(question)
        return AnswerDraft(None, (), META)


@pytest.fixture(autouse=True)
def no_account(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a client was built or a connection was opened")

    monkeypatch.setattr("app.composition.anthropic_client", refuse)
    monkeypatch.setattr("eval.wiring.bedrock_client", refuse)
    monkeypatch.setattr("app.composition.embedding_model", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    shutil.copytree(DATA_DIR / "policy", tmp_path / "policy")
    shutil.copytree(DATA_DIR / "recordings", tmp_path / "recordings")
    return tmp_path


def replay(data_dir: Path) -> ReplayAnswerWriter:
    return replay_answer_writer(answer_store(data_dir), Provider.ANTHROPIC)


def failure(retriever: PassageRetriever, writer: AnswerWriter, *asked: PolicyQuestion) -> str:
    with pytest.raises(QuestionFailed) as failed:
        evaluate_questions(asked, retriever, writer)
    assert failed.value.__context__ is None  # the original error may repeat the question
    return str(failed.value)


def test_every_frozen_question_is_replayed_with_the_passages_of_the_hybrid() -> None:
    questions = load_questions(DATA_DIR)
    retriever = policy_retriever(DATA_DIR)

    answers = evaluate_questions(questions, retriever, replay(DATA_DIR))

    assert [evaluated.question.id for evaluated in answers] == [one.id for one in questions]
    for evaluated in answers:
        found = {passage.number for passage in retriever.retrieve(evaluated.question.text)}
        sent = [passage.number for passage in evaluated.answer.passages]
        assert sent == sorted(found) and len(sent) == PASSAGES_SENT
    metrics = compute_policy_metrics(answers, NO_HITS, MODEL_PRICES)
    assert metrics.cost.calls == 20
    counts = [
        metrics.correct,
        metrics.not_answered,
        metrics.correctly_not_answered,
        metrics.wrong_and_shown,
    ]
    assert sum(share.count for share in counts) == 20


def test_what_the_model_returned_is_kept_beside_a_withheld_answer() -> None:
    returned = AnswerDraft("Es la mitad.", (DraftCitation("8", "la mitad del neto a pagar"),), META)
    writer = FakeAnswerWriter(returned)

    (evaluated,) = evaluate_questions([CAP], FakePassageRetriever(CLAUSE), writer)

    assert evaluated.returned == returned
    assert score(evaluated) is Score.NOT_ANSWERED
    assert len(writer.requests) == 1  # asking again would be paid again with a real writer


def test_a_question_without_passages_needs_no_recording(tmp_path: Path) -> None:
    nothing_recorded = replay(tmp_path)

    (evaluated,) = evaluate_questions([OTHER], FakePassageRetriever(), nothing_recorded)

    assert evaluated.answer.outcome == NotInPolicy(NotInPolicyCause.NOTHING_RETRIEVED)
    assert (evaluated.returned, evaluated.answer.meta) == (None, None)
    assert score(evaluated) is Score.CORRECTLY_NOT_ANSWERED


def test_a_missing_recording_names_the_question_and_never_its_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    message = failure(FakePassageRetriever(CLAUSE), replay(tmp_path), CAP)

    assert message == "RecordingMissing in question Q01"
    assert CANARY not in caplog.text


def test_the_first_question_that_fails_is_the_one_named() -> None:
    questions = load_questions(DATA_DIR)
    edited = questions[4].model_copy(update={"text": "¿Cuál es la tasa mensual?"})

    writer = FailingWriter(fails_on=edited.text)

    message = failure(FakePassageRetriever(CLAUSE), writer, questions[0], edited)

    assert message == "ConnectionError in question Q05"


def test_a_question_without_a_vector_is_named() -> None:
    new = CAP.model_copy(update={"id": "Q21"})

    assert failure(policy_retriever(DATA_DIR), replay(DATA_DIR), new) == (
        "VectorMissing in question Q21"
    )


def test_a_recording_of_an_earlier_prompt_is_stale(data: Path) -> None:
    path = data / "recordings" / "policy-answers.jsonl"
    text = path.read_text(encoding="utf-8")
    recorded = json.loads(text.split("\n")[0])["prompt_sha256"]
    path.write_text(text.replace(recorded, "0" * 64), encoding="utf-8")

    message = failure(policy_retriever(data), replay(data), *load_questions(data))

    assert message == "RecordingMissing in question Q01"


def test_vectors_made_again_after_the_paid_run_name_the_question_they_change(data: Path) -> None:
    """The vector is valid for the check, but it now finds other clauses for one question."""
    store = vector_store(data)
    lines = (data / "policy" / "embeddings.jsonl").read_text(encoding="utf-8").splitlines()
    vectors = [store.of_subject(json.loads(line)["subject"]) for line in lines]
    clause = store.of_subject("clause:20")
    assert clause is not None
    store.replace_all(
        vector.model_copy(update={"vector": clause.vector})
        if vector.subject == "question:Q12"
        else vector
        for vector in vectors
        if vector is not None
    )
    require_current_vectors(data, vector_store(data))

    message = failure(policy_retriever(data), replay(data), *load_questions(data))

    assert message == "RecordingMissing in question Q12"


def test_the_replay_writes_nothing(data: Path) -> None:
    path = data / "recordings" / "policy-answers.jsonl"
    before = path.read_bytes()

    evaluate_questions(load_questions(data), policy_retriever(data), replay(data))

    assert path.read_bytes() == before
    assert len(AnswerRecordingStore(path).keys) == 20
