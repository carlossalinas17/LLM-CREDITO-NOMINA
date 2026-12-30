"""The builders that the commands of the evaluation and the demo share."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from app import composition, settings
from app.core.capacity import CapacityCalculated, CapacityWithheld
from app.core.document import DocumentText
from app.core.money import Money
from app.core.policy_answer import AnswerDraft
from app.core.receipt import FieldName, RawExtraction
from app.infrastructure.spend_guard import InputTooLong, SpendGuard
from app.settings import Provider
from eval import policy_questions, wiring
from eval.corpus import build
from eval.corpus.pdf_layouts import render_layout_a
from eval.corpus.records import as_printed
from tests.corpus import extraction_of, receipt_from_seed
from tests.fakes import FakeExtractor, StubMessagesClient, text_block
from tests.receipts import CLEAN_EXTRACTION, SOURCE_TEXT, response_of

MOVED = [
    "Approval",
    "NoAnswerWriter",
    "PolicyRetrievers",
    "RunNotApproved",
    "answer_model_id",
    "answer_store",
    "answering_retriever",
    "anthropic_client",
    "approve",
    "embedding_model",
    "ledger_path",
    "local_embedder",
    "policy_retriever",
    "policy_retrievers",
    "recording_store",
    "replay_answer_writer",
    "replay_extractor",
    "spend_guard",
    "vector_store",
]
PRINTED = as_printed(receipt_from_seed(1))  # net pay 10,000.00, with a loan of 2,000.00


@pytest.fixture
def guard(tmp_path: Path) -> SpendGuard:
    environment = {"NOMINA_ALLOW_SPEND": "1"}
    approval = composition.approve(Provider.ANTHROPIC, True, "", environment)
    return composition.spend_guard(tmp_path, approval)


def test_the_guard_refuses_a_call_over_the_100000_tokens_of_its_price(guard: SpendGuard) -> None:
    assert guard.reserve("claude-haiku-5-5", 100_000, 16_000) == 0

    with pytest.raises(InputTooLong):
        guard.reserve("claude-haiku-5-5", 100_001, 16_000)


def answer_with(reply: str, monkeypatch: pytest.MonkeyPatch) -> StubMessagesClient:
    client = StubMessagesClient(text_block(reply))
    monkeypatch.setattr("app.composition.anthropic_client", lambda: client)
    return client


def files_in(directory: Path) -> list[str]:
    return [
        path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file()
    ]


@pytest.mark.parametrize("name", MOVED)
def test_a_moved_builder_is_defined_in_the_app_and_still_offered_to_the_evaluation(
    name: str,
) -> None:
    builder = getattr(composition, name)

    assert builder.__module__ == "app.composition"
    assert getattr(wiring, name) is builder


@pytest.mark.parametrize(
    "name", ["bedrock_client", "live_answer_writer", "live_extractor", "trial_answer_store"]
)
def test_what_records_or_only_the_evaluation_uses_stays_out_of_the_app(name: str) -> None:
    assert getattr(wiring, name).__module__ == "eval.wiring"
    assert not hasattr(composition, name)


def test_the_data_directory_is_a_setting_of_the_app() -> None:
    assert (settings.DATA_DIR / "policy" / "politica-credito.md").is_file()
    assert build.DATA_DIR is settings.DATA_DIR


def test_the_policy_is_loaded_by_the_app() -> None:
    policy = composition.load_policy(settings.DATA_DIR)

    assert [clause.number for clause in policy] == list(range(1, 21))
    assert policy_questions.load_policy is composition.load_policy


def test_a_receipt_is_analyzed_with_the_rules_and_the_policy_of_the_demo() -> None:
    analysis = composition.receipt_analysis(FakeExtractor(extraction_of(PRINTED))).execute(
        render_layout_a(PRINTED)
    )

    # 40% of 12,000.00, which is the net pay with the loan added, minus the loan.
    assert analysis.capacity == CapacityCalculated(Money(280_000), Money(200_000), 4000)


def test_a_receipt_that_fails_a_rule_gets_no_capacity() -> None:
    altered = replace(PRINTED, net_pay=PRINTED.net_pay + 1)

    analysis = composition.receipt_analysis(FakeExtractor(extraction_of(altered))).execute(
        render_layout_a(altered)
    )

    assert {finding.rule for finding in analysis.outcome.findings} == {"net_pay"}
    assert analysis.outcome.in_review(FieldName.NET_PAY)
    assert isinstance(analysis.capacity, CapacityWithheld)


def test_the_bare_extractor_counts_its_call_and_records_nothing(
    guard: SpendGuard, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = answer_with(json.dumps(response_of(CLEAN_EXTRACTION)), monkeypatch)

    extraction = composition.anthropic_extractor(guard).extract(DocumentText(SOURCE_TEXT))

    assert isinstance(extraction, RawExtraction)
    assert extraction.header == CLEAN_EXTRACTION.header
    assert [request["model"] for request in client.requests] == ["claude-haiku-5-5"]
    assert guard.spent > 0
    assert files_in(tmp_path) == ["recordings/spend-ledger.json"]


def test_the_bare_answer_writer_counts_its_call_and_records_nothing(
    guard: SpendGuard, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = answer_with('{"answer": null, "citations": []}', monkeypatch)
    passages = composition.load_policy(settings.DATA_DIR)[:2]

    draft = composition.anthropic_answer_writer(guard, Provider.ANTHROPIC).write("¿?", passages)

    assert isinstance(draft, AnswerDraft)
    assert (draft.answer, draft.meta.model_id) == (None, "claude-haiku-5-5")
    assert len(client.requests) == 1
    assert guard.spent > 0
    assert files_in(tmp_path) == ["recordings/spend-ledger.json"]


def test_a_provider_without_an_answer_writer_is_refused_before_any_call(
    guard: SpendGuard, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = answer_with("{}", monkeypatch)

    with pytest.raises(composition.NoAnswerWriter):
        composition.anthropic_answer_writer(guard, Provider.BEDROCK)

    assert client.requests == []
    assert files_in(tmp_path) == []
