"""Run the use case over the corpus and keep the true values beside each result."""

from collections.abc import Iterable

from app.core.analyze_receipt import AnalysisFailed, AnalyzeReceipt
from app.core.ports import FieldExtractor
from app.core.receipt import ReferenceUnreadable
from app.core.validation import default_rules
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.infrastructure.pdf_text_reader import PdfTextReader
from app.settings import CAPACITY_POLICY
from eval.corpus.build import DocumentFailed
from eval.corpus.cases import CorpusReceipt
from eval.corpus.cfdi_writer import write_cfdi
from eval.corpus.pdf_layouts import render_layout_a
from eval.metrics import EvaluatedReceipt


def evaluate(
    receipts: Iterable[CorpusReceipt], extractor: FieldExtractor
) -> tuple[EvaluatedReceipt, ...]:
    """Analyze every receipt. The first one that fails stops the run: a metric needs them all."""
    use_case = AnalyzeReceipt(
        PdfTextReader(), extractor, default_rules(), CAPACITY_POLICY, InMemoryAuditLog()
    )
    return tuple(_evaluate(use_case, receipt) for receipt in receipts)


def _evaluate(use_case: AnalyzeReceipt, receipt: CorpusReceipt) -> EvaluatedReceipt:
    try:
        return _analyze(use_case, receipt)
    except AnalysisFailed as error:
        error_type = error.error_type
    except Exception as error:
        error_type = type(error).__name__
    # Raised outside the except block, so the original error is not chained to this one.
    raise DocumentFailed(receipt.id, error_type)


def _analyze(use_case: AnalyzeReceipt, receipt: CorpusReceipt) -> EvaluatedReceipt:
    expected = read_cfdi(write_cfdi(receipt.source))
    if isinstance(expected, ReferenceUnreadable):
        raise ValueError("the generated XML cannot be read back")
    # With the XML every extraction error would be caught, which would hide the real error rate.
    tampering = receipt.tampering
    supplied = expected if tampering is not None and tampering.supply_reference else None
    analysis = use_case.execute(render_layout_a(receipt.printed), supplied)
    return EvaluatedReceipt(receipt.id, analysis, expected, tampering)
