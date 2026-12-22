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


def build_corpus(data_dir: Path, seed: int = SEED) -> None:
    """Generate every file under `data_dir`."""
    corpus_dir = data_dir / "corpus"
    corpus_dir.mkdir(parents=True, exist_ok=True)
    entries = [_write(corpus_dir, receipt) for receipt in corpus_receipts(seed)]
    manifest = json.dumps({"seed": seed, "receipts": entries}, indent=2)
    (data_dir / "manifest.json").write_text(f"{manifest}\n", encoding="utf-8", newline="\n")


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
