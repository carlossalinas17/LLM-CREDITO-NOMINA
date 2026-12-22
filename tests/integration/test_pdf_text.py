"""Layout A and the PDF reader: what a receipt prints is what is read, value by value."""

from dataclasses import replace

from app.core.analyze_receipt import AnalyzeReceipt
from app.core.document import DocumentText
from app.core.validation import default_rules
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.infrastructure.pdf_text_reader import PdfTextReader
from app.settings import CAPACITY_POLICY
from eval.corpus.cfdi_writer import write_cfdi
from eval.corpus.pdf_layouts import render_layout_a
from eval.corpus.records import as_printed
from tests.corpus import PRINTED, RECEIPT, extraction_of, pdf_with_pages
from tests.fakes import FakeExtractor

# Recordings are found by the hash of the text, so it must be the same on every platform.
# A change here means that every recorded extraction has to be made again.
RECEIPT_TEXT_SHA256 = "ca8235bad3106324fdb3d0dc1f6d66a66ba6c5465e66fac44e9d3981c20c2052"


def text_of(content: bytes) -> str:
    document = PdfTextReader().read(content)
    assert isinstance(document, DocumentText)
    return document.text


def test_the_net_pay_is_read_with_its_label() -> None:
    assert "NETO A PAGAR 10,000.00" in text_of(render_layout_a(PRINTED))


def test_pages_are_read_in_order_and_nothing_is_corrected() -> None:
    assert text_of(pdf_with_pages("NETO 10.000,0O", "", "TOTAI 5")) == "NETO 10.000,0O\n\nTOTAI 5"


def test_every_printed_value_passes_the_rules_and_agrees_with_the_xml() -> None:
    use_case = AnalyzeReceipt(
        PdfTextReader(),
        FakeExtractor(extraction_of(PRINTED)),
        default_rules(),
        CAPACITY_POLICY,
        InMemoryAuditLog(),
    )

    analysis = use_case.execute(render_layout_a(PRINTED), read_cfdi(write_cfdi(RECEIPT)))

    assert analysis.receipt.net_pay.value is not None
    assert analysis.outcome.findings == ()


def test_a_receipt_without_other_payments_does_not_mention_them() -> None:
    without = replace(RECEIPT, other_payments=())

    assert "OTROS PAGOS" in text_of(render_layout_a(PRINTED))
    assert "OTROS PAGOS" not in text_of(render_layout_a(as_printed(without)))


def test_the_receipt_says_that_it_is_synthetic() -> None:
    assert "DOCUMENTO SINTÉTICO, SIN VALIDEZ FISCAL" in text_of(render_layout_a(PRINTED))


def test_the_same_receipt_gives_the_same_file_and_the_pinned_text() -> None:
    content = render_layout_a(PRINTED)

    assert content == render_layout_a(PRINTED)
    assert b"/CreationDate (D:20000101" in content  # not the clock, which two renders can share
    assert DocumentText(text_of(content)).sha256 == RECEIPT_TEXT_SHA256
