"""What the demo offers, without the web: its samples and, in a local mode, an uploaded receipt."""

from pathlib import Path

from app.composition import receipt_analysis, recording_store, replay_extractor
from app.core.analyze_receipt import AnalysisFailed, AnalyzeReceipt, ReceiptAnalysis
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.infrastructure.pdf_text_reader import page_count
from app.infrastructure.replay_extractor import RecordingMissing
from app.settings import (
    DEMO_SAMPLES,
    EXTRACTION_PROVIDER,
    MAX_PDF_BYTES,
    MAX_PDF_PAGES,
    MAX_XML_BYTES,
    SAMPLES_WITH_XML,
    ErrorCode,
    Origin,
)


class RequestRefused(Exception):
    """The demo gives no result, for a reason that has its own code. It repeats no input."""

    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code)
        self.code = code


class SamplesMissing(Exception):
    """A listed sample has no file. The message is written to be shown to who started the demo."""


class DemoService:
    """A sample is answered by `replay` in every mode, so it never makes a real call."""

    def __init__(self, data_dir: Path, replay: AnalyzeReceipt) -> None:
        self._corpus = data_dir / "corpus"
        self._replay = replay

    def analyze_sample(self, sample_id: str) -> tuple[ReceiptAnalysis, Origin]:
        if sample_id not in DEMO_SAMPLES:  # before it is part of a path
            raise RequestRefused(ErrorCode.UNKNOWN_ITEM)
        content = (self._corpus / f"{sample_id}.pdf").read_bytes()
        reference = None
        if sample_id in SAMPLES_WITH_XML:
            reference = read_cfdi((self._corpus / f"{sample_id}.xml").read_bytes())
        return self._replay.execute(content, reference), Origin.RECORDED

    def analyze_upload(self, pdf: bytes, xml: bytes | None) -> tuple[ReceiptAnalysis, Origin]:
        """Analyze a receipt that was recorded before, by its text. Another one is refused."""
        _check_limits(pdf, xml)
        reference = None if xml is None else read_cfdi(xml)
        try:
            return self._replay.execute(pdf, reference), Origin.RECORDED
        except AnalysisFailed as failure:
            if failure.error_type != RecordingMissing.__name__:
                raise
        raise RequestRefused(ErrorCode.NO_RECORDING)


def _check_limits(pdf: bytes, xml: bytes | None) -> None:
    """The sizes go first, so PDFium never opens a file that is too large."""
    if len(pdf) > MAX_PDF_BYTES:
        raise RequestRefused(ErrorCode.PDF_TOO_LARGE)
    if xml is not None and len(xml) > MAX_XML_BYTES:
        raise RequestRefused(ErrorCode.XML_TOO_LARGE)
    pages = page_count(pdf)  # None: not a PDF, which is a result in review and not an error
    if pages is not None and pages > MAX_PDF_PAGES:
        raise RequestRefused(ErrorCode.TOO_MANY_PAGES)


def demo_service(data_dir: Path) -> DemoService:
    """The service that answers from the committed recordings. It holds no provider.

    Git ignores the files of the samples, so they are checked here, for whoever starts the demo.
    """
    names = [f"{sample_id}.pdf" for sample_id in DEMO_SAMPLES]
    names += [f"{sample_id}.xml" for sample_id in sorted(SAMPLES_WITH_XML)]
    missing = [name for name in names if not (data_dir / "corpus" / name).is_file()]
    if missing:
        raise SamplesMissing(
            f"the samples cannot be shown without these files: {', '.join(missing)}. "
            "To generate them, run: uv run python -m eval corpus"
        )
    replay = replay_extractor(recording_store(data_dir), EXTRACTION_PROVIDER)
    return DemoService(data_dir, receipt_analysis(replay))
