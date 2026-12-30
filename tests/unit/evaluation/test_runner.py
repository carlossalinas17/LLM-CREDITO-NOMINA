"""The runner: which receipts see their XML, and what a failure may show."""

from pathlib import Path

import pytest

from app.core.receipt import FieldName, RawExtraction
from app.core.review import ReviewStatus
from app.infrastructure.replay_extractor import RecordingStore, ReplayExtractor
from app.settings import MODEL_PRICES
from eval.corpus.build import DocumentFailed
from eval.corpus.cases import SEED, CorpusReceipt, corpus_receipts
from eval.metrics import EvaluatedReceipt, Share, compute_metrics
from eval.runner import evaluate
from tests.corpus import extraction_of
from tests.fakes import FakeExtractor

RECEIPTS = corpus_receipts(SEED)
CLEAN = RECEIPTS[0]
TAMPERED = [receipt for receipt in RECEIPTS if receipt.tampering]


def evaluate_one(receipt: CorpusReceipt, extraction: RawExtraction) -> EvaluatedReceipt:
    (evaluated,) = evaluate([receipt], FakeExtractor(extraction))
    return evaluated


def test_the_xml_of_an_untampered_receipt_only_scores_it() -> None:
    extraction = extraction_of(CLEAN.printed)
    # Another name that the receipt prints, so only the XML could tell that it is wrong.
    wrong = extraction.header[FieldName.EMPLOYEE_NAME]
    header = {**extraction.header, FieldName.EMPLOYER_NAME: wrong}

    evaluated = evaluate_one(CLEAN, RawExtraction(header, extraction.lines, extraction.meta))

    assert evaluated.analysis.outcome.status is ReviewStatus.ACCEPTED
    prices = {extraction.meta.model_id: next(iter(MODEL_PRICES.values()))}
    employer = compute_metrics([evaluated], prices).fields[FieldName.EMPLOYER_NAME]
    assert (employer.accuracy, employer.wrong_accepted) == (Share(0, 1), Share(1, 1))


@pytest.mark.parametrize("receipt", TAMPERED, ids=lambda receipt: receipt.tampering.kind)
def test_a_tampered_receipt_sees_its_xml_only_when_its_label_says_so(
    receipt: CorpusReceipt,
) -> None:
    evaluated = evaluate_one(receipt, extraction_of(receipt.printed))

    # The XML has the true values, so with it the reference rule would report every tampering.
    rules = {finding.rule for finding in evaluated.analysis.outcome.findings}
    assert receipt.tampering is not None
    assert rules == {receipt.tampering.rule}
    assert ("reference" in rules) == receipt.tampering.supply_reference


def test_every_receipt_is_evaluated_in_order_with_its_label() -> None:
    receipts = [CLEAN, TAMPERED[0]]

    evaluated = evaluate(receipts, FakeExtractor(extraction_of(CLEAN.printed)))

    assert [(one.id, one.tampering) for one in evaluated] == [
        (receipt.id, receipt.tampering) for receipt in receipts
    ]


def test_a_missing_recording_stops_the_run_and_names_the_receipt(tmp_path: Path) -> None:
    replay = ReplayExtractor(RecordingStore(tmp_path / "none.jsonl"), "model")

    with pytest.raises(DocumentFailed) as failure:
        evaluate([CLEAN], replay)

    assert str(failure.value) == "RecordingMissing in document nomina-001"


def test_a_failure_outside_the_use_case_shows_only_its_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("eval.runner.write_cfdi", lambda receipt: b"")

    with pytest.raises(DocumentFailed) as failure:
        evaluate([CLEAN], FakeExtractor(None))

    assert str(failure.value) == "ValueError in document nomina-001"
    assert failure.value.__context__ is None
