"""Replay the receipts and the policy questions, measure them and write the results of the README.

It makes no call. Every recording must have its paid call in the spend ledger, so a response
that a fake left in the recordings is never published as a result.
"""

import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date
from pathlib import Path
from typing import Any

from app.infrastructure.answer_schema import ANSWER_PROMPT_VERSION
from app.infrastructure.atomic_file import replace_text
from app.infrastructure.extraction_schema import PROMPT_VERSION
from app.infrastructure.jsonl_store import CallRecording
from app.infrastructure.replay_answer_writer import (
    AnswerRecording,
    AnswerRecordingStore,
    message_sha256,
)
from app.infrastructure.replay_extractor import Recording, RecordingStore
from app.infrastructure.spend_guard import read_ledger
from app.settings import (
    ANSWER_MODEL_IDS,
    EMBEDDING_MODEL_ID,
    EXTRACTION_MODEL_IDS,
    EXTRACTION_PROVIDER,
    MODEL_PRICES,
    PASSAGES_SENT,
    Provider,
)
from eval.corpus.build import DocumentFailed
from eval.corpus.cases import CorpusReceipt, corpus_receipts
from eval.metrics import compute_metrics
from eval.policy_metrics import EvaluatedAnswer, compute_policy_metrics, retriever_hits
from eval.policy_questions import QuestionFailed, load_policy, load_questions
from eval.policy_runner import evaluate_questions
from eval.policy_table import PolicyLabels, render_policy_section
from eval.policy_vectors import require_current_vectors
from eval.record import TextChanged
from eval.runner import evaluate
from eval.table import ResultsNotPublished, RunLabels, render_table, replace_table
from eval.wiring import (
    answer_store,
    ledger_path,
    policy_retrievers,
    recording_store,
    replay_answer_writer,
    replay_extractor,
    vector_store,
)

_MODEL_ID = EXTRACTION_MODEL_IDS[EXTRACTION_PROVIDER]
# The published answers are the ones of the Anthropic API, which was the approved run.
_ANSWER_PROVIDER = Provider.ANTHROPIC
_ANSWER_MODEL_ID = ANSWER_MODEL_IDS[_ANSWER_PROVIDER]


class RecordingNotPaid(Exception):
    """No settled call of the ledger has the model and the tokens of this recording."""


@dataclass(frozen=True, slots=True)
class _Evaluation:
    """What one evaluation publishes, and the recordings behind it."""

    text: str
    measured: int
    recordings: Mapping[str, CallRecording]  # by the id of the receipt or the question
    unused: int


def publish_results(data_dir: Path, readme: Path, check: bool) -> tuple[int, int]:
    """Return how many receipts and questions were measured. A failure leaves the README as it was.

    With `check` nothing is written: results that differ, or a recording that nothing uses, are
    an error.
    """
    require_current_vectors(data_dir, vector_store(data_dir))
    receipts, questions = _evaluate_receipts(data_dir), _evaluate_policy(data_dir)
    _require_paid_calls(receipts.recordings, questions.recordings, ledger_path(data_dir))

    # Read with universal newlines: Git may have changed them, and that is not a difference.
    current = readme.read_text(encoding="utf-8")
    updated = replace_table(current, f"{receipts.text}\n\n{questions.text}")
    if check:
        _require_no_unused(receipts, "the corpus")
        _require_no_unused(questions, "the policy questions")
        if updated != current:
            raise ResultsNotPublished(
                f"the results table of {readme.name} is stale; run: python -m eval run"
            )
    elif updated != current:
        replace_text(readme, updated)
    return receipts.measured, questions.measured


def _evaluate_receipts(data_dir: Path) -> _Evaluation:
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    store = recording_store(data_dir)
    receipts = corpus_receipts(manifest["seed"])
    evaluated = evaluate(receipts, replay_extractor(store, EXTRACTION_PROVIDER))
    recordings = _recordings_of(receipts, manifest, store)
    table = render_table(
        _labels(manifest, recordings.values()), compute_metrics(evaluated, MODEL_PRICES)
    )
    return _Evaluation(table, len(evaluated), recordings, _unused(store.keys, recordings))


def _evaluate_policy(data_dir: Path) -> _Evaluation:
    store = answer_store(data_dir)
    policy, questions = load_policy(data_dir), load_questions(data_dir)
    retrievers = policy_retrievers(data_dir)
    writer = replay_answer_writer(store, _ANSWER_PROVIDER)
    answers = evaluate_questions(questions, retrievers.hybrid, writer)
    recordings = _answer_recordings_of(answers, store)
    first, last = _days(recordings.values())
    labels = PolicyLabels(
        questions=len(questions),
        clauses=len(policy),
        model_id=_ANSWER_MODEL_ID,
        prompt_version=ANSWER_PROMPT_VERSION,
        first_recorded=first,
        last_recorded=last,
        embedding_model_id=EMBEDDING_MODEL_ID,
        passages_sent=PASSAGES_SENT,
    )
    hits = retriever_hits(questions, retrievers)
    section = render_policy_section(labels, compute_policy_metrics(answers, hits, MODEL_PRICES))
    return _Evaluation(section, len(answers), recordings, _unused(store.keys, recordings))


def _recordings_of(
    receipts: Sequence[CorpusReceipt], manifest: Mapping[str, Any], store: RecordingStore
) -> dict[str, Recording]:
    """The recording of each receipt, by its id. The replay has already used every one."""
    hashes = {entry["id"]: entry["text_sha256"] for entry in manifest["receipts"]}
    recordings = {}
    for receipt in receipts:
        recording = store.find(hashes.get(receipt.id, ""), PROMPT_VERSION, _MODEL_ID)
        if recording is None:  # the replay found it by the text, so the manifest is what differs
            raise DocumentFailed(receipt.id, TextChanged.__name__)
        recordings[receipt.id] = recording
    return recordings


def _answer_recordings_of(
    answers: Iterable[EvaluatedAnswer], store: AnswerRecordingStore
) -> dict[str, AnswerRecording]:
    """The recording of each question, by its id. One without passages made no call."""
    recordings = {}
    for evaluated in answers:
        question, passages = evaluated.question, evaluated.answer.passages
        if passages:
            sent = message_sha256(question.text, passages)
            recording = store.find(sent, ANSWER_PROMPT_VERSION, _ANSWER_MODEL_ID)
            assert recording is not None  # the replay has already used it
            recordings[question.id] = recording
    return recordings


def _require_paid_calls(
    receipts: Mapping[str, CallRecording], questions: Mapping[str, CallRecording], ledger: Path
) -> None:
    """Match one to one: a call pays for a single recording, of a receipt or of a question.

    A call that is left over, such as a trial, is not an error.
    """
    paid = Counter(
        (call.model_id, call.input_tokens, call.output_tokens)
        for call in read_ledger(ledger)
        if call.settled
    )
    for failed, recordings in ((DocumentFailed, receipts), (QuestionFailed, questions)):
        for subject_id, recording in recordings.items():
            call = (recording.model_id, recording.input_tokens, recording.output_tokens)
            if not paid[call]:
                raise failed(subject_id, RecordingNotPaid.__name__)
            paid[call] -= 1


def _unused(keys: frozenset[tuple[str, str, str]], used: Mapping[str, CallRecording]) -> int:
    return len(keys - {recording.key for recording in used.values()})


def _require_no_unused(evaluation: _Evaluation, user: str) -> None:
    if evaluation.unused:
        raise ResultsNotPublished(f"{evaluation.unused} recordings are not used by {user}")


def _days(recordings: Iterable[CallRecording]) -> tuple[date, date]:
    """The first and the last day, in UTC: they do not depend on where the table is generated."""
    days = [recording.recorded_at.astimezone(UTC).date() for recording in recordings]
    return min(days), max(days)


def _labels(manifest: Mapping[str, Any], recordings: Iterable[Recording]) -> RunLabels:
    entries = manifest["receipts"]
    first, last = _days(recordings)
    return RunLabels(
        receipts=len(entries),
        seed=manifest["seed"],
        layouts=tuple(sorted({entry["layout"] for entry in entries})),
        # The label arrives with the scans; a receipt without it is digital.
        has_scans=any(entry.get("document_type") == "scan" for entry in entries),
        model_id=_MODEL_ID,
        prompt_version=PROMPT_VERSION,
        first_recorded=first,
        last_recorded=last,
    )
