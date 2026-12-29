"""What every FieldExtractor must do. To cover another extractor, add it to EXTRACTORS.

Each entry builds an extractor whose provider answers with the given result.
"""

import json
import os
import socket
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.analyze_receipt import AnalyzeReceipt, ReceiptAnalysis
from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, FieldExtractor, RejectionCode
from app.core.receipt import ExtractionMeta, RawExtraction, Receipt
from app.core.review import ReviewReason
from app.core.validation import default_rules
from app.infrastructure.anthropic_extractor import AnthropicExtractor
from app.infrastructure.bedrock_extractor import BedrockExtractor
from app.infrastructure.extraction_schema import PROMPT_VERSION
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.infrastructure.replay_extractor import (
    RecordingExtractor,
    RecordingStore,
    ReplayExtractor,
)
from app.infrastructure.spend_guard import SpendGuard
from app.settings import (
    BUDGET_MICRO_USD,
    CAPACITY_POLICY,
    EXTRACTION_MODEL_IDS,
    EXTRACTION_PROVIDER,
    MODEL_PRICES,
    Provider,
)
from eval.corpus.build import DATA_DIR
from eval.wiring import RunNotApproved, approve, live_extractor
from tests.fakes import (
    FakeExtractor,
    FakeReader,
    StubConverseClient,
    StubMessagesClient,
    text_block,
)
from tests.receipts import CLEAN_EXTRACTION, CLEAN_RECEIPT, SOURCE_TEXT, response_of

type Result = RawExtraction | ExtractionRejected
type Build = Callable[[Result], FieldExtractor]

DOCUMENT = DocumentText(SOURCE_TEXT)
META = replace(
    CLEAN_EXTRACTION.meta,
    model_id=EXTRACTION_MODEL_IDS[EXTRACTION_PROVIDER],
    prompt_version=PROMPT_VERSION,
)
ACCEPTED = replace(CLEAN_EXTRACTION, meta=META)
REJECTED = ExtractionRejected(RejectionCode.MALFORMED, META)


def fake(result: Result, directory: Path) -> FieldExtractor:
    return FakeExtractor(result)


def replayed(result: Result, directory: Path) -> FieldExtractor:
    path = directory / "extraction.jsonl"
    RecordingExtractor(FakeExtractor(result), RecordingStore(path), "region").extract(DOCUMENT)
    return ReplayExtractor(RecordingStore(path), META.model_id)


def response_text(result: Result) -> str:
    """What a stub client answers: a valid response, or a text that is not JSON."""
    return json.dumps(response_of(result)) if isinstance(result, RawExtraction) else "not JSON"


def guard_in(directory: Path) -> SpendGuard:
    ledger = directory / "spend-ledger.json"
    return SpendGuard(ledger, MODEL_PRICES, BUDGET_MICRO_USD, budget_alert="demo-alert")


def anthropic(result: Result, directory: Path) -> FieldExtractor:
    client = StubMessagesClient(text_block(response_text(result)))
    model_id = EXTRACTION_MODEL_IDS[Provider.ANTHROPIC]
    return AnthropicExtractor(client, guard_in(directory), model_id, 16_000, 2_000)


def bedrock(result: Result, directory: Path) -> FieldExtractor:
    client = StubConverseClient({"text": response_text(result)})
    model_id = EXTRACTION_MODEL_IDS[Provider.BEDROCK]
    return BedrockExtractor(client, guard_in(directory), model_id, 16_000, 2_000)


def live_anthropic(result: Result, directory: Path) -> FieldExtractor:
    """It runs only with `-m live` and NOMINA_ALLOW_SPEND=1."""
    return live(Provider.ANTHROPIC, result, directory)


def live_bedrock(result: Result, directory: Path) -> FieldExtractor:
    """It runs only with `-m live`, NOMINA_ALLOW_SPEND=1 and NOMINA_BUDGET_ALERT=<name>."""
    return live(Provider.BEDROCK, result, directory)


def live(provider: Provider, result: Result, directory: Path) -> FieldExtractor:
    """The real service: one billable call per test, counted in the committed ledger."""
    if isinstance(result, ExtractionRejected):
        pytest.skip("a real model cannot be asked to break the schema")
    alert = os.environ.get("NOMINA_BUDGET_ALERT", "")
    try:
        approval = approve(provider, True, alert, os.environ)
    except RunNotApproved as error:
        pytest.skip(str(error))
    return live_extractor(DATA_DIR, RecordingStore(directory / "extraction.jsonl"), approval)


EXTRACTORS = [
    pytest.param(fake, id="fake"),
    pytest.param(replayed, id="replay"),
    pytest.param(anthropic, id="anthropic"),
    pytest.param(bedrock, id="bedrock"),
    pytest.param(live_anthropic, id="live-anthropic", marks=pytest.mark.live),
    pytest.param(live_bedrock, id="live-bedrock", marks=pytest.mark.live),
]


@pytest.fixture(params=EXTRACTORS)
def build(request: pytest.FixtureRequest, tmp_path: Path) -> Build:
    return lambda result: request.param(result, tmp_path)


@pytest.fixture(autouse=True)
def no_network_and_no_credentials(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if request.node.get_closest_marker("live"):
        return

    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_PROFILE",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_PROFILE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "none"))
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "none"))


def assert_complete(meta: ExtractionMeta) -> None:
    assert meta.model_id in EXTRACTION_MODEL_IDS.values()
    assert meta.prompt_version == PROMPT_VERSION
    assert min(meta.input_tokens, meta.output_tokens, meta.latency_ms) > 0


def test_every_value_is_a_string_with_evidence_from_the_document(build: Build) -> None:
    extraction = build(ACCEPTED).extract(DOCUMENT)

    assert isinstance(extraction, RawExtraction)
    printed = [(field.value, field.evidence) for field in extraction.header.values()]
    printed += [(line.amount, line.evidence) for line in extraction.lines]
    assert len(printed) == 15
    for value, evidence in printed:
        assert isinstance(value, str)
        assert evidence
        assert value in evidence
        assert evidence in SOURCE_TEXT
    assert_complete(extraction.meta)


def test_a_rejection_keeps_its_code_and_its_cost(build: Build) -> None:
    rejected = build(REJECTED).extract(DOCUMENT)

    assert isinstance(rejected, ExtractionRejected)
    assert rejected.code is RejectionCode.MALFORMED
    assert_complete(rejected.meta)


def analysis_with(extractor: FieldExtractor) -> ReceiptAnalysis:
    use_case = AnalyzeReceipt(
        FakeReader(DOCUMENT), extractor, default_rules(), CAPACITY_POLICY, InMemoryAuditLog()
    )
    return use_case.execute(b"%PDF synthetic")


def values_of(receipt: Receipt) -> list[object]:
    lines = [(line.kind, line.sat_code, line.concept, line.amount) for line in receipt.lines]
    return [field.value for field in receipt.header] + lines


def test_a_clean_receipt_is_accepted_with_any_extractor(build: Build) -> None:
    analysis = analysis_with(build(ACCEPTED))

    # Not the evidence: a real model may choose a longer fragment, and the rules accept it.
    assert analysis.outcome.findings == ()
    assert values_of(analysis.receipt) == values_of(CLEAN_RECEIPT)


def test_a_rejection_accepts_no_value_with_any_extractor(build: Build) -> None:
    analysis = analysis_with(build(REJECTED))

    assert [field.raw for field in analysis.receipt.header] == [None] * 11
    assert analysis.receipt.lines == ()
    assert [finding.reason for finding in analysis.outcome.findings] == [
        ReviewReason.EXTRACTION_REJECTED
    ]
