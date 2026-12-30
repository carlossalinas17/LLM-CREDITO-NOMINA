"""Replay the recorded corpus, measure it and write the results table of the README.

It makes no call. Every recording must have its paid call in the spend ledger, so a response
that a fake left in the recordings is never published as a result.
"""

import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC
from pathlib import Path
from typing import Any

from app.infrastructure.atomic_file import replace_text
from app.infrastructure.extraction_schema import PROMPT_VERSION
from app.infrastructure.replay_extractor import Recording, RecordingStore
from app.infrastructure.spend_guard import read_ledger
from app.settings import EXTRACTION_MODEL_IDS, EXTRACTION_PROVIDER, MODEL_PRICES
from eval.corpus.build import DocumentFailed
from eval.corpus.cases import CorpusReceipt, corpus_receipts
from eval.metrics import compute_metrics
from eval.record import TextChanged
from eval.runner import evaluate
from eval.table import ResultsNotPublished, RunLabels, render_table, replace_table
from eval.wiring import ledger_path, recording_store, replay_extractor

_MODEL_ID = EXTRACTION_MODEL_IDS[EXTRACTION_PROVIDER]


class RecordingNotPaid(Exception):
    """No settled call of the ledger has the model and the tokens of this recording."""


def publish_results(data_dir: Path, readme: Path, check: bool) -> int:
    """Return the number of receipts measured. A failure leaves the README as it was.

    With `check` nothing is written: a table that differs, or a recording that the corpus does
    not use, is an error.
    """
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    store = recording_store(data_dir)
    receipts = corpus_receipts(manifest["seed"])
    evaluated = evaluate(receipts, replay_extractor(store, EXTRACTION_PROVIDER))
    recordings = _recordings_of(receipts, manifest, store)
    _require_paid_calls(recordings, ledger_path(data_dir))

    table = render_table(
        _labels(manifest, recordings.values()), compute_metrics(evaluated, MODEL_PRICES)
    )
    # Read with universal newlines: Git may have changed them, and that is not a difference.
    current = readme.read_text(encoding="utf-8")
    updated = replace_table(current, table)
    if check:
        _require_no_unused(store, recordings.values())
        if updated != current:
            raise ResultsNotPublished(
                f"the results table of {readme.name} is stale; run: python -m eval run"
            )
    elif updated != current:
        replace_text(readme, updated)
    return len(evaluated)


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


def _require_paid_calls(recordings: Mapping[str, Recording], ledger: Path) -> None:
    """Match one to one: a call pays for a single recording."""
    paid = Counter(
        (call.model_id, call.input_tokens, call.output_tokens)
        for call in read_ledger(ledger)
        if call.settled
    )
    for receipt_id, recording in recordings.items():
        call = (recording.model_id, recording.input_tokens, recording.output_tokens)
        if not paid[call]:
            raise DocumentFailed(receipt_id, RecordingNotPaid.__name__)
        paid[call] -= 1


def _require_no_unused(store: RecordingStore, used: Iterable[Recording]) -> None:
    unused = store.keys - {recording.key for recording in used}
    if unused:
        raise ResultsNotPublished(f"{len(unused)} recordings are not used by the corpus")


def _labels(manifest: Mapping[str, Any], recordings: Iterable[Recording]) -> RunLabels:
    entries = manifest["receipts"]
    # In UTC, so the date does not depend on where the table is generated.
    days = [recording.recorded_at.astimezone(UTC).date() for recording in recordings]
    return RunLabels(
        receipts=len(entries),
        seed=manifest["seed"],
        layouts=tuple(sorted({entry["layout"] for entry in entries})),
        # The label arrives with the scans; a receipt without it is digital.
        has_scans=any(entry.get("document_type") == "scan" for entry in entries),
        model_id=_MODEL_ID,
        prompt_version=PROMPT_VERSION,
        first_recorded=min(days),
        last_recorded=max(days),
    )
