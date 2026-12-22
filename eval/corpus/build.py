"""Write the corpus: a PDF and an XML per receipt, and the manifest that labels them.

The files are regenerated and git ignores them. The manifest is committed: its hashes prove
that a new build has the same texts. It holds no value of any receipt; those are in the XML.
"""

import json
from pathlib import Path

from app.core.ports import ReadFailure
from app.infrastructure.pdf_text_reader import PdfTextReader
from eval.corpus.cases import SEED, CorpusReceipt, corpus_receipts
from eval.corpus.cfdi_writer import write_cfdi
from eval.corpus.pdf_layouts import render_layout_a

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"


class DocumentFailed(Exception):
    """An error reduced to what may be shown: its type and the document it happened in."""

    def __init__(self, document_id: str, error_type: str) -> None:
        super().__init__(f"{error_type} in document {document_id}")


def build_corpus(data_dir: Path, seed: int = SEED) -> int:
    """Generate every file under `data_dir` and return the number of receipts."""
    corpus_dir = data_dir / "corpus"
    corpus_dir.mkdir(parents=True, exist_ok=True)
    entries = [_build_document(corpus_dir, receipt) for receipt in corpus_receipts(seed)]
    manifest = json.dumps({"seed": seed, "receipts": entries}, indent=2)
    (data_dir / "manifest.json").write_text(f"{manifest}\n", encoding="utf-8", newline="\n")
    return len(entries)


def _build_document(corpus_dir: Path, receipt: CorpusReceipt) -> dict[str, object]:
    try:
        return _write(corpus_dir, receipt)
    except Exception as error:
        error_type = type(error).__name__
    # Raised outside the except block, so the original error is not chained to this one.
    raise DocumentFailed(receipt.id, error_type)


def _write(corpus_dir: Path, receipt: CorpusReceipt) -> dict[str, object]:
    """Write the two files of a receipt and return its entry of the manifest."""
    content = render_layout_a(receipt.printed)
    document = PdfTextReader().read(content)
    if isinstance(document, ReadFailure):
        raise ValueError("the rendered PDF cannot be read back")
    (corpus_dir / f"{receipt.id}.pdf").write_bytes(content)
    (corpus_dir / f"{receipt.id}.xml").write_bytes(write_cfdi(receipt.source))
    tampering = receipt.tampering
    return {
        "id": receipt.id,
        "layout": "A",
        "cases": receipt.cases,
        "tampering": tampering
        and {
            "kind": tampering.kind,
            "fields": tampering.fields,
            "rule": tampering.rule,
            "supply_reference": tampering.supply_reference,
        },
        "text_sha256": document.sha256,
    }
