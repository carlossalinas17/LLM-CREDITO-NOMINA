"""What the demo offers, without the web: its samples, each one analyzed on every request."""

from pathlib import Path

from app.composition import receipt_analysis, recording_store, replay_extractor
from app.core.analyze_receipt import AnalyzeReceipt, ReceiptAnalysis
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.settings import DEMO_SAMPLES, EXTRACTION_PROVIDER, SAMPLES_WITH_XML, Origin


class UnknownItem(Exception):
    """The id is not in the lists of the demo. It is not repeated: it is what the client wrote."""


class DemoService:
    """A sample is answered by `replay` in every mode, so it never makes a real call."""

    def __init__(self, data_dir: Path, replay: AnalyzeReceipt) -> None:
        self._corpus = data_dir / "corpus"
        self._replay = replay

    def analyze_sample(self, sample_id: str) -> tuple[ReceiptAnalysis, Origin]:
        if sample_id not in DEMO_SAMPLES:  # before it is part of a path
            raise UnknownItem
        content = (self._corpus / f"{sample_id}.pdf").read_bytes()
        reference = None
        if sample_id in SAMPLES_WITH_XML:
            reference = read_cfdi((self._corpus / f"{sample_id}.xml").read_bytes())
        return self._replay.execute(content, reference), Origin.RECORDED


def demo_service(data_dir: Path) -> DemoService:
    """The service that answers from the committed recordings. It holds no provider."""
    replay = replay_extractor(recording_store(data_dir), EXTRACTION_PROVIDER)
    return DemoService(data_dir, receipt_analysis(replay))
