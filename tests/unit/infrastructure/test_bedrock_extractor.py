"""The Bedrock adapter against a stub client: no test here can reach a real service."""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.bedrock_extractor import BedrockExtractor, ConverseClient
from app.infrastructure.extraction_schema import (
    EXTRACTION_SCHEMA,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    user_message,
)
from app.infrastructure.spend_guard import SpendGuard, SpendStopped, TokenPrice
from tests.fakes import StubConverseClient
from tests.receipts import CLEAN_EXTRACTION, SOURCE_TEXT, response_of

DOCUMENT = DocumentText(SOURCE_TEXT)
META = ExtractionMeta("profile-a", PROMPT_VERSION, 900, 300, 1_200)
TEXT = {"text": json.dumps(response_of(CLEAN_EXTRACTION))}
THINKING = {"reasoningContent": {"reasoningText": {"text": "NETO A PAGAR", "signature": "s"}}}


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return tmp_path / "spend-ledger.json"


def extractor(client: ConverseClient, ledger: Path, budget: int = 5_000_000) -> BedrockExtractor:
    prices = {"profile-a": TokenPrice(input=100_000, output=500_000)}
    guard = SpendGuard(ledger, prices, budget, budget_alert="demo-alert")
    return BedrockExtractor(
        client, guard, "profile-a", max_output_tokens=16_000, input_margin_tokens=2_000
    )


def the_call(ledger: Path) -> dict[str, Any]:
    (call,) = json.loads(ledger.read_text(encoding="utf-8"))["calls"]
    return dict(call)


def test_the_request_has_the_documented_shape_and_nothing_else(ledger: Path) -> None:
    client = StubConverseClient(TEXT)

    extractor(client, ledger).extract(DOCUMENT)

    (request,) = client.requests
    schema = request["outputConfig"]["textFormat"]["structure"]["jsonSchema"].pop("schema")
    assert json.loads(schema) == EXTRACTION_SCHEMA
    # Equal, not "contains": no sampling parameter, tool or tool choice may be sent.
    assert request == {
        "modelId": "profile-a",
        "system": [{"text": SYSTEM_PROMPT}],
        "messages": [{"role": "user", "content": [{"text": user_message(DOCUMENT)}]}],
        "inferenceConfig": {"maxTokens": 16_000},
        "outputConfig": {
            "textFormat": {
                "type": "json_schema",
                "structure": {"jsonSchema": {"name": "payroll_receipt"}},
            }
        },
    }


def test_the_text_block_is_read_and_the_thinking_is_not(ledger: Path) -> None:
    client = StubConverseClient(THINKING, TEXT)

    assert extractor(client, ledger).extract(DOCUMENT) == replace(CLEAN_EXTRACTION, meta=META)


def test_the_tokens_and_the_latency_of_the_response_reach_meta_and_the_ledger(
    ledger: Path,
) -> None:
    client = StubConverseClient(TEXT, input_tokens=1_501, output_tokens=2_000, latency_ms=7)

    result = extractor(client, ledger).extract(DOCUMENT)

    assert result.meta == ExtractionMeta("profile-a", PROMPT_VERSION, 1_501, 2_000, 7)
    call = the_call(ledger)
    assert (call["input_tokens"], call["output_tokens"]) == (1_501, 2_000)
    assert (call["cost_micro_usd"], call["settled"]) == (1_151, True)


@pytest.mark.parametrize(
    ("blocks", "stop_reason"),
    [
        ([TEXT], "max_tokens"),
        ([TEXT], "model_context_window_exceeded"),
        ([TEXT], "content_filtered"),
        ([THINKING], "end_turn"),
        ([], "end_turn"),
    ],
    ids=["cut", "context full", "filtered", "only thinking", "empty"],
)
def test_a_truncated_or_textless_response_is_incomplete_and_keeps_its_cost(
    blocks: list[dict[str, Any]], stop_reason: str, ledger: Path
) -> None:
    client = StubConverseClient(*blocks, stop_reason=stop_reason)

    result = extractor(client, ledger).extract(DOCUMENT)

    assert result == ExtractionRejected(RejectionCode.INCOMPLETE, META)
    assert the_call(ledger)["settled"] is True


def test_a_response_outside_the_schema_is_rejected_by_the_shared_check(ledger: Path) -> None:
    approved = {"text": json.dumps(response_of(CLEAN_EXTRACTION) | {"approved": True})}

    result = extractor(StubConverseClient(approved), ledger).extract(DOCUMENT)

    assert result == ExtractionRejected(RejectionCode.EXTRA_FIELD, META)


def test_the_worst_case_is_reserved_before_the_call(ledger: Path) -> None:
    class Failing:
        def converse(self, **request: Any) -> dict[str, Any]:
            self.reserved = the_call(ledger)
            self.size = len(json.dumps(request).encode("utf-8"))
            raise TimeoutError

    client = Failing()
    with pytest.raises(TimeoutError):
        extractor(client, ledger).extract(DOCUMENT)

    # A token has at least one byte, so the size in bytes is never below the tokens.
    assert client.reserved["input_tokens"] == client.size + 2_000
    assert client.reserved["output_tokens"] == 16_000
    # Nobody knows whether the call was charged, so it stays at its worst case.
    assert the_call(ledger) == client.reserved
    assert client.reserved["settled"] is False


def test_the_guard_stops_the_call_before_the_client_is_used(ledger: Path) -> None:
    client = StubConverseClient(TEXT)

    with pytest.raises(SpendStopped):
        extractor(client, ledger, budget=100).extract(DOCUMENT)

    assert client.requests == []
