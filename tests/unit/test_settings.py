"""The settings of the demo: which samples it lists and how much it accepts."""

from app import settings
from app.core.receipt import LineKind
from app.settings import CAPACITY_POLICY, DEMO_SAMPLES, SAMPLES_WITH_XML
from eval.corpus.cases import SEED, CorpusReceipt, corpus_receipts
from tests.corpus import extraction_of

RECEIPTS = {receipt.id: receipt for receipt in corpus_receipts(SEED)}


def has_loan(receipt: CorpusReceipt) -> bool:
    return any(
        line.kind is LineKind.DEDUCTION and line.sat_code in CAPACITY_POLICY.loan_codes
        for line in extraction_of(receipt.printed).lines
    )


def test_the_samples_are_six_receipts_of_the_corpus_with_the_three_mandatory_cases() -> None:
    samples = [RECEIPTS[sample] for sample in DEMO_SAMPLES]

    assert len(set(DEMO_SAMPLES)) == 6
    assert any(sample.tampering is None and has_loan(sample) for sample in samples)
    assert {"net_pay_altered", "amount_differs_from_xml"} <= {
        sample.tampering.kind for sample in samples if sample.tampering
    }


def test_a_sample_has_its_xml_when_only_the_xml_shows_what_was_altered() -> None:
    compared = {
        sample
        for sample in DEMO_SAMPLES
        if (tampering := RECEIPTS[sample].tampering) and tampering.supply_reference
    }

    assert compared == SAMPLES_WITH_XML == {"nomina-030"}


def test_the_limits_are_those_of_the_spec() -> None:
    assert (settings.MAX_PDF_BYTES, settings.MAX_PDF_PAGES) == (5_242_880, 5)
    assert settings.MAX_XML_BYTES == 1_048_576
    assert settings.MAX_QUESTION_CHARS == 300
