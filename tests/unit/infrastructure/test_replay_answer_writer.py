"""Recorded answers: what is kept from a call, and when it may stand in for a new one."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.answer_question import AnswerFailed, AnswerPolicyQuestion
from app.core.policy_answer import AnswerDraft, Answered, DraftCitation
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure import answer_schema
from app.infrastructure.answer_schema import (
    ANSWER_PROMPT_VERSION,
    answer_prompt_sha256,
    user_message,
)
from app.infrastructure.dense_retriever import DenseRetriever, embedded_text
from app.infrastructure.replay_answer_writer import (
    AnswerRecordingStore,
    RecordingAnswerWriter,
    ReplayAnswerWriter,
    message_sha256,
)
from app.infrastructure.replay_extractor import RecordingMissing
from tests.fakes import FakeAnswerWriter, FakeEmbedder

QUESTION = "¿Cuál es el plazo máximo para ZUQX850230AB4?"
CAP = Passage(8, "Tope", "El tope de descuento es 40% del neto a pagar.")
TERM = Passage(16, "Plazo", "El plazo máximo del crédito es de 36 meses.")
RATE = Passage(17, "Tasa", "La tasa de interés es fija, de 24% anual.")
SENT = (CAP, TERM)
META = ExtractionMeta("model-a", ANSWER_PROMPT_VERSION, 900, 60, 1_200)
# The second citation would fail a check. It is kept anyway: the checks run on every replay.
CITATIONS = (
    DraftCitation("16", "El plazo máximo del crédito es de 36 meses."),
    DraftCitation("99", "Una cita de una cláusula que no se envió."),
)
DRAFT = AnswerDraft("Es de 36 meses.", CITATIONS, META)
NOW = datetime(2026, 12, 29, 18, 30, tzinfo=UTC)

type Result = AnswerDraft | AnswerRejected


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "recordings" / "policy-answers.jsonl"


def recorder(path: Path, result: Result) -> RecordingAnswerWriter:
    store = AnswerRecordingStore(path)
    return RecordingAnswerWriter(FakeAnswerWriter(result), store, "a-region", now=lambda: NOW)


def replay(
    path: Path,
    question: str = QUESTION,
    passages: Sequence[Passage] = SENT,
    model_id: str = "model-a",
) -> Result:
    return ReplayAnswerWriter(AnswerRecordingStore(path), model_id).write(question, passages)


@pytest.mark.parametrize(
    "result",
    [DRAFT, AnswerDraft(None, (), META), *(AnswerRejected(code, META) for code in RejectionCode)],
    ids=["answer", "null answer", *RejectionCode],
)
def test_a_result_is_returned_recorded_and_replayed_unchanged(result: Result, path: Path) -> None:
    assert recorder(path, result).write(QUESTION, SENT) == result

    assert replay(path) == result


def test_a_recording_keeps_the_response_and_everything_about_the_call(path: Path) -> None:
    recorder(path, DRAFT).write(QUESTION, SENT)

    (line,) = path.read_text(encoding="utf-8").splitlines()
    kept = json.loads(line)
    assert kept == {
        "message_sha256": hashlib.sha256(user_message(QUESTION, SENT).encode()).hexdigest(),
        "prompt_version": ANSWER_PROMPT_VERSION,
        "prompt_sha256": answer_prompt_sha256(),
        "model_id": "model-a",
        "region": "a-region",
        "recorded_at": "2026-12-29T18:30:00Z",
        "input_tokens": 900,
        "output_tokens": 60,
        "latency_ms": 1_200,
        "outcome": "ok",
        "answer": {
            "answer": "Es de 36 meses.",
            "citations": [
                {
                    "passage_id": "16",
                    "quote": "El plazo máximo del crédito es de 36 meses.",
                },
                {"passage_id": "99", "quote": "Una cita de una cláusula que no se envió."},
            ],
        },
        "rejection_code": None,
    }
    assert list(kept) == sorted(kept)


def test_a_rejection_is_recorded_without_any_part_of_the_response(path: Path) -> None:
    recorder(path, AnswerRejected(RejectionCode.EXTRA_FIELD, META)).write(QUESTION, SENT)

    kept = json.loads(path.read_text(encoding="utf-8"))
    assert (kept["outcome"], kept["rejection_code"]) == ("rejected", "extra_field")
    assert kept["answer"] is None


@pytest.mark.parametrize(
    ("question", "passages"),
    [
        ("¿Cuál es el plazo mínimo?", SENT),
        (QUESTION, (TERM,)),
        (QUESTION, (TERM, CAP)),
        (QUESTION, (CAP, replace(TERM, text="El plazo máximo del crédito es de 48 meses."))),
        (QUESTION, (CAP, replace(TERM, heading="Plazos"))),
        (QUESTION, (CAP, replace(TERM, number=15))),
    ],
    ids=["question", "count", "order", "text", "heading", "number"],
)
def test_another_message_needs_a_new_recording(
    question: str, passages: Sequence[Passage], path: Path
) -> None:
    recorder(path, DRAFT).write(QUESTION, SENT)

    with pytest.raises(RecordingMissing, match="a new recording is needed"):
        replay(path, question, passages)

    assert replay(path) == DRAFT


@pytest.mark.parametrize(
    ("part", "changed"),
    [
        ("SYSTEM_PROMPT", "another prompt"),
        ("ANSWER_SCHEMA", {"type": "object"}),
        ("EFFORT", "medium"),
    ],
)
def test_a_prompt_edited_without_a_new_version_needs_a_new_recording(
    part: str, changed: object, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder(path, DRAFT).write(QUESTION, SENT)
    monkeypatch.setattr(answer_schema, part, changed)

    with pytest.raises(RecordingMissing):
        replay(path)


def test_another_prompt_version_or_model_needs_a_new_recording(path: Path) -> None:
    earlier = replace(DRAFT, meta=replace(META, prompt_version="earlier"))
    recorder(path, earlier).write(QUESTION, SENT)
    with pytest.raises(RecordingMissing):
        replay(path)

    recorder(path, DRAFT).write(QUESTION, SENT)
    with pytest.raises(RecordingMissing):
        replay(path, model_id="model-b")
    assert replay(path) == DRAFT


VECTORS = {CAP: (0.8, 0.6), TERM: (1.0, 0.0), RATE: (0.0, 1.0)}


def use_case(
    writer: RecordingAnswerWriter | ReplayAnswerWriter,
    vectors: Mapping[Passage, tuple[float, float]],
) -> AnswerPolicyQuestion:
    """Two of the three clauses are sent, chosen by the vectors. The question is at (1, 0)."""
    clauses = FakeEmbedder({embedded_text(clause): vectors[clause] for clause in vectors})
    questions = FakeEmbedder({QUESTION: (1.0, 0.0)})
    return AnswerPolicyQuestion(DenseRetriever(tuple(vectors), clauses, questions, 2), writer)


def test_vectors_that_leave_the_same_message_keep_the_recording_valid(path: Path) -> None:
    answered = replace(DRAFT, citations=CITATIONS[:1])
    recorded = use_case(recorder(path, answered), VECTORS).execute(QUESTION)
    changed = VECTORS | {CAP: (1.0, 0.0), TERM: (0.8, 0.6)}  # now the other one is closer

    replayed = use_case(ReplayAnswerWriter(AnswerRecordingStore(path), "model-a"), changed).execute(
        QUESTION
    )

    assert replayed == recorded
    assert isinstance(replayed.outcome, Answered)
    assert replayed.passages == SENT


def test_vectors_that_change_the_passages_need_a_new_recording(path: Path) -> None:
    use_case(recorder(path, DRAFT), VECTORS).execute(QUESTION)
    changed = VECTORS | {CAP: (0.0, 1.0), RATE: (0.8, 0.6)}

    with pytest.raises(AnswerFailed) as failure:
        use_case(ReplayAnswerWriter(AnswerRecordingStore(path), "model-a"), changed).execute(
            QUESTION
        )

    assert failure.value.error_type == "RecordingMissing"


def test_without_recordings_the_error_shows_only_the_hash_of_the_message(path: Path) -> None:
    with pytest.raises(RecordingMissing) as missing:
        replay(path)

    assert message_sha256(QUESTION, SENT) in str(missing.value)
    assert "ZUQX850230AB4" not in str(missing.value)
    assert "plazo" not in str(missing.value)


def test_a_question_that_is_not_valid_unicode_has_a_hash_too() -> None:
    assert len(message_sha256("\ud800", SENT)) == 64
    assert message_sha256("\ud800", SENT) != message_sha256("\ud801", SENT)


@pytest.mark.parametrize(
    "damage",
    [
        {"outcome": "rejected"},
        {"answer": None},
        {"rejection_code": "malformed"},
        {"input_tokens": "36 meses"},
        {"answer": {"answer": "36 meses", "citations": [{"passage_id": "16"}]}},
        {"answer": {"answer": "36 meses", "citations": [], "approved": True}},
        {"approved": "36 meses"},
    ],
    ids=["outcome", "no answer", "both results", "tokens", "no quote", "extra", "extra field"],
)
def test_a_damaged_recording_is_refused_without_showing_its_values(
    damage: dict[str, object], path: Path
) -> None:
    recorder(path, DRAFT).write(QUESTION, SENT)
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | damage), encoding="utf-8")

    with pytest.raises(ValidationError) as refused:
        AnswerRecordingStore(path)

    assert "36 meses" not in str(refused.value)
