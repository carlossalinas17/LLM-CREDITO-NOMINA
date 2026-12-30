"""Record the real extraction of every receipt of the corpus, once.

A run continues the earlier ones: a receipt with a valid recording is not paid for again. A
recorded rejection is a result too; asking again until it goes well would flatter the metrics.
"""

import json
from pathlib import Path

from app.core.document import DocumentText
from app.core.ports import FieldExtractor, ReadFailure
from app.infrastructure.pdf_text_reader import PdfTextReader
from app.infrastructure.replay_extractor import RecordingMissing
from app.infrastructure.spend_guard import SpendStopped
from eval.corpus.build import DocumentFailed
from eval.corpus.cases import corpus_receipts
from eval.corpus.pdf_layouts import render_layout_a
from eval.wiring import Approval, live_extractor, recording_store, replay_extractor


class TextChanged(Exception):
    """The generator no longer gives the text of the manifest: a recording would be useless."""


def record_corpus(data_dir: Path, approval: Approval) -> tuple[int, int]:
    """Return how many receipts were recorded now and how many already were.

    The first failed call stops the run, because the next ones would probably fail and be
    charged too. What was recorded before it is kept.
    """
    documents = _frozen_documents(data_dir)
    store = recording_store(data_dir)
    recorded = replay_extractor(store, approval.provider)
    pending = {id_: text for id_, text in documents.items() if not _has(recorded, text)}
    extractor = live_extractor(data_dir, store, approval)
    for receipt_id, document in pending.items():
        _record(extractor, receipt_id, document)
    return len(pending), len(documents) - len(pending)


def _frozen_documents(data_dir: Path) -> dict[str, DocumentText]:
    """Read every receipt again and check it against the manifest, before any call."""
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    hashes = {entry["id"]: entry["text_sha256"] for entry in manifest["receipts"]}
    documents = {}
    for receipt in corpus_receipts(manifest["seed"]):
        document = PdfTextReader().read(render_layout_a(receipt.printed))
        if isinstance(document, ReadFailure) or document.sha256 != hashes.get(receipt.id):
            raise DocumentFailed(receipt.id, TextChanged.__name__)
        documents[receipt.id] = document
    return documents


def _has(recorded: FieldExtractor, document: DocumentText) -> bool:
    try:
        recorded.extract(document)
    except RecordingMissing:
        return False
    return True


def _record(extractor: FieldExtractor, receipt_id: str, document: DocumentText) -> None:
    try:
        extractor.extract(document)
        return
    except SpendStopped:  # it says nothing about this document
        raise
    except Exception as error:
        error_type = type(error).__name__
    # Raised outside the except block, so the original error is not chained to this one.
    raise DocumentFailed(receipt_id, error_type)
