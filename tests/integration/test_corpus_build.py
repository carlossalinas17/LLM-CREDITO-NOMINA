"""The generated corpus: every case is there, every label is true, and a seed fixes it all."""

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.core.analyze_receipt import AnalyzeReceipt, ReceiptAnalysis
from app.core.capacity import CapacityCalculated
from app.core.document import DocumentText
from app.core.normalization import normalize
from app.core.receipt import (
    FieldName,
    LineKind,
    PayrollType,
    RawExtraction,
    RawField,
    RawLine,
    ReferenceReceipt,
)
from app.core.validation import default_rules
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.infrastructure.pdf_text_reader import PdfTextReader
from app.settings import CAPACITY_POLICY
from eval.corpus.build import DATA_DIR, build_corpus
from eval.corpus.cases import SEED, CorpusReceipt, corpus_receipts
from tests.corpus import extraction_of
from tests.fakes import FakeExtractor
from tests.receipts import CLEAN_EXTRACTION

RECEIPTS = corpus_receipts(SEED)
CLEAN = [receipt for receipt in RECEIPTS if receipt.tampering is None]
TAMPERED = {receipt.tampering.kind: receipt for receipt in RECEIPTS if receipt.tampering}

AMOUNTS = {"total_earnings", "total_other_payments", "total_deductions", "net_pay"}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("data")
    build_corpus(directory, SEED)
    return directory


def manifest_of(directory: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((directory / "manifest.json").read_bytes())
    return manifest


def reference_of(directory: Path, receipt: CorpusReceipt) -> ReferenceReceipt:
    reference = read_cfdi((directory / "corpus" / f"{receipt.id}.xml").read_bytes())
    assert isinstance(reference, ReferenceReceipt)
    return reference


def analyze(directory: Path, receipt: CorpusReceipt, *, with_xml: bool) -> ReceiptAnalysis:
    """Run the real reader and rules on what an extraction without errors would return."""
    use_case = AnalyzeReceipt(
        PdfTextReader(),
        FakeExtractor(extraction_of(receipt.printed)),
        default_rules(),
        CAPACITY_POLICY,
        InMemoryAuditLog(),
    )
    content = (directory / "corpus" / f"{receipt.id}.pdf").read_bytes()
    return use_case.execute(content, reference_of(directory, receipt) if with_xml else None)


def findings_of(analysis: ReceiptAnalysis) -> set[tuple[FieldName | None, str]]:
    return {(finding.field, finding.rule) for finding in analysis.outcome.findings}


def test_the_corpus_has_every_mandatory_case_and_six_tampered_receipts(built: Path) -> None:
    receipts = manifest_of(built)["receipts"]
    clean = [receipt for receipt in receipts if receipt["tampering"] is None]

    assert (len(receipts), len(clean)) == (30, 24)
    assert len({receipt["id"] for receipt in receipts}) == 30
    assert {receipt["layout"] for receipt in receipts} == {"A"}
    assert not any(receipt["cases"] for receipt in receipts if receipt["tampering"])
    assert set(Counter(case for receipt in clean for case in receipt["cases"])) == {
        "other_payments_present",
        "other_payments_absent",
        "loan_code_009",
        "loan_code_010",
        "loan_code_011",
        "code_004_with_keyword",
        "code_004_without_keyword",
        "extraordinary_payroll",
    }


@pytest.mark.parametrize("receipt", CLEAN, ids=lambda receipt: receipt.id)
def test_a_clean_receipt_agrees_with_its_xml_and_with_its_labels(
    built: Path, receipt: CorpusReceipt
) -> None:
    reference = reference_of(built, receipt)
    analysis = analyze(built, receipt, with_xml=True)
    extraordinary = reference.payroll_type is PayrollType.EXTRAORDINARY
    codes = {line.sat_code for line in reference.lines if line.kind is LineKind.DEDUCTION}
    labels = {
        "other_payments_absent"
        if reference.total_other_payments is None
        else "other_payments_present"
    }
    labels |= {f"loan_code_{code}" for code in codes & CAPACITY_POLICY.loan_codes if code}
    if extraordinary:
        labels.add("extraordinary_payroll")
        assert findings_of(analysis) == {(None, "extraordinary_payroll")}
    else:
        assert findings_of(analysis) == set()
        assert isinstance(analysis.capacity, CapacityCalculated)
        loans = sum(
            line.amount.cents
            for line in reference.lines
            if line.sat_code in CAPACITY_POLICY.loan_codes and line.amount
        )
        if "004" in codes:
            by_keyword = analysis.capacity.loans.cents > loans
            labels.add("code_004_with_keyword" if by_keyword else "code_004_without_keyword")

    assert set(receipt.cases) == labels


@pytest.mark.parametrize(
    ("kind", "fields", "rule"),
    [
        ("net_pay_altered", AMOUNTS, "net_pay"),
        ("rfc_check_digit_broken", {"employee_rfc"}, "rfc"),
        ("curp_malformed", {"employee_curp"}, "curp"),
        ("period_inverted", {"period_start", "period_end"}, "period"),
        ("deduction_line_dropped", {"total_deductions", "deduction_lines"}, "line_totals"),
        ("amount_differs_from_xml", {"total_earnings", "earning_lines", "net_pay"}, "reference"),
    ],
)
def test_a_tampered_receipt_is_caught_by_its_rule_in_its_fields(
    built: Path, kind: str, fields: set[str], rule: str
) -> None:
    receipt = TAMPERED[kind]
    only_the_xml_shows_it = rule == "reference"
    (label,) = [
        entry["tampering"] for entry in manifest_of(built)["receipts"] if entry["id"] == receipt.id
    ]

    assert {**label, "fields": set(label["fields"])} == {
        "kind": kind,
        "fields": fields,
        "rule": rule,
        "supply_reference": only_the_xml_shows_it,
    }
    analysis = analyze(built, receipt, with_xml=only_the_xml_shows_it)
    assert findings_of(analysis) == {(FieldName(field), rule) for field in fields}
    if only_the_xml_shows_it:
        assert findings_of(analyze(built, receipt, with_xml=False)) == set()


def test_the_altered_net_pay_is_1000_pesos_above_the_one_in_the_xml(built: Path) -> None:
    receipt = TAMPERED["net_pay_altered"]

    assert receipt.printed.net_pay == reference_of(built, receipt).net_pay.cents + 100_000


def test_the_dropped_deduction_line_is_the_loan() -> None:
    receipt = TAMPERED["deduction_line_dropped"]

    dropped = set(receipt.source.deductions) - set(receipt.printed.deductions)
    assert [entry.sat_code for entry in dropped] == ["009"]


def test_every_receipt_is_of_another_employee() -> None:
    assert len({receipt.source.employee.rfc for receipt in RECEIPTS}) == len(RECEIPTS)


def test_every_identifier_has_an_impossible_date() -> None:
    dates = [
        yymmdd
        for receipt in RECEIPTS
        for values in (receipt.source, receipt.printed)
        for yymmdd in (
            values.employee.rfc[4:10],
            values.employee.curp[4:10],
            values.employer.rfc[3:9],
        )
    ]

    assert len(dates) == 180
    for yymmdd in dates:
        for century in (1900, 2000):
            with pytest.raises(ValueError, match=r"day|month"):
                date(century + int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:]))


def test_the_manifest_has_the_hash_of_every_text_and_no_value_of_a_receipt(built: Path) -> None:
    text = (built / "manifest.json").read_text(encoding="utf-8")
    hashes = {}
    for receipt in RECEIPTS:
        document = PdfTextReader().read((built / "corpus" / f"{receipt.id}.pdf").read_bytes())
        assert isinstance(document, DocumentText)
        hashes[receipt.id] = document.sha256
        for person in (receipt.source.employee, receipt.printed.employee):
            assert not [value for value in (person.name, person.rfc, person.curp) if value in text]
        assert receipt.source.employer.rfc not in text

    entries = manifest_of(built)["receipts"]
    assert {entry["id"]: entry["text_sha256"] for entry in entries} == hashes


def test_the_same_seed_gives_the_same_files_and_another_seed_other_texts(
    built: Path, tmp_path: Path
) -> None:
    build_corpus(tmp_path / "same", SEED)
    build_corpus(tmp_path / "other", SEED + 1)

    names = sorted(path.relative_to(built) for path in built.rglob("*.*"))
    assert len(names) == 61  # a PDF and an XML per receipt, and the manifest
    for name in names:
        assert (tmp_path / "same" / name).read_bytes() == (built / name).read_bytes()
    first, second = (
        {entry["text_sha256"] for entry in manifest_of(directory)["receipts"]}
        for directory in (built, tmp_path / "other")
    )
    assert first.isdisjoint(second)


def test_the_committed_manifest_is_the_one_the_generator_writes(built: Path) -> None:
    assert manifest_of(DATA_DIR) == manifest_of(built)


@pytest.mark.parametrize("receipt", RECEIPTS, ids=lambda receipt: receipt.id)
def test_every_printed_amount_date_and_payroll_type_of_the_frozen_text_can_be_normalized(
    built: Path, receipt: CorpusReceipt
) -> None:
    """The text is the one of the committed manifest, so a paid extraction can be scored."""
    document = PdfTextReader().read((built / "corpus" / f"{receipt.id}.pdf").read_bytes())
    assert isinstance(document, DocumentText)
    frozen = {entry["id"]: entry["text_sha256"] for entry in manifest_of(DATA_DIR)["receipts"]}
    assert document.sha256 == frozen[receipt.id]

    # Taken from the text itself, in printed order, and not from what a model would return.
    amounts = re.findall(r"(?<!\S)\S*\.[0-9]{2}(?!\S)", document.text)
    dates = re.findall(r"\S+/\S+/[0-9]{4}", document.text)
    payroll_types = re.findall(r"TIPO DE NÓMINA: (.*\S)", document.text)
    header = [FieldName.PERIOD_START, FieldName.PERIOD_END, FieldName.PAYROLL_TYPE]
    normalized, unparsed = normalize(
        RawExtraction(
            {
                name: RawField(text, text)
                for name, text in zip(header, dates + payroll_types, strict=True)
            },
            tuple(RawLine(LineKind.EARNING, None, "-", text, text) for text in amounts),
            CLEAN_EXTRACTION.meta,
        )
    )

    printed = receipt.printed
    sections = (
        (printed.earnings, printed.total_earnings),
        (printed.deductions, printed.total_deductions),
        (printed.other_payments, printed.total_other_payments),
    )
    expected = [
        cents
        for entries, total in sections
        if total is not None
        for cents in (*(entry.cents for entry in entries), total)
    ]
    assert unparsed == ()
    assert [line.amount.cents for line in normalized.lines if line.amount] == [
        *expected,
        printed.net_pay,
    ]
    assert normalized.period_start.value == printed.period_start
    assert normalized.period_end.value == printed.period_end
    names = {"O": PayrollType.ORDINARY, "E": PayrollType.EXTRAORDINARY}
    assert normalized.payroll_type.value is names[printed.payroll_type]
