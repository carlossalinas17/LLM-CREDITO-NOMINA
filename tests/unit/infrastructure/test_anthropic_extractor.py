"""The Anthropic adapter against a stub client: no test here can reach a real service."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.anthropic_extractor import AnthropicExtractor, MessagesClient
from app.infrastructure.extraction_schema import (
    EXTRACTION_SCHEMA,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    user_message,
)
from app.infrastructure.spend_guard import SpendGuard, SpendStopped, TokenPrice
from tests.fakes import StubMessagesClient, text_block
from tests.receipts import CLEAN_EXTRACTION, SOURCE_TEXT, response_of

DOCUMENT = DocumentText(SOURCE_TEXT)
META = ExtractionMeta("model-a", PROMPT_VERSION, 900, 300, 1_200)
TEXT = text_block(json.dumps(response_of(CLEAN_EXTRACTION)))
THINKING = SimpleNamespace(type="thinking", thinking="NETO A PAGAR", signature="s")


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return tmp_path / "spend-ledger.json"


def extractor(
    client: MessagesClient,
    ledger: Path,
    budget: int = 5_000_000,
    model_id: str = "model-a",
    elapsed_ns: int = 1_200_000_000,
) -> AnthropicExtractor:
    prices = {"model-a": TokenPrice(input=100_000, output=500_000)}
    guard = SpendGuard(ledger, prices, budget, budget_alert="")
    return AnthropicExtractor(
        client,
        guard,
        model_id,
        max_output_tokens=16_000,
        input_margin_tokens=2_000,
        clock=iter([7, 7 + elapsed_ns]).__next__,
    )


def the_call(ledger: Path) -> dict[str, Any]:
    (call,) = json.loads(ledger.read_text(encoding="utf-8"))["calls"]
    return dict(call)


def test_the_request_has_the_documented_shape_and_nothing_else(ledger: Path) -> None:
    client = StubMessagesClient(TEXT)

    extractor(client, ledger).extract(DOCUMENT)

    # Equal, not "contains": no sampling parameter, thinking, tool or prefill may be sent.
    assert client.requests == [
        {
            "model": "model-a",
            "max_tokens": 16_000,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_message(DOCUMENT)}],
            "output_config": {
                "effort": "low",
                "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA},
            },
        }
    ]


@pytest.mark.parametrize(
    "blocks",
    [[TEXT], [THINKING, TEXT], [text_block("NETO A PAGAR"), TEXT]],
    ids=["only text", "after thinking", "after another text"],
)
def test_the_last_text_block_is_the_answer(blocks: list[SimpleNamespace], ledger: Path) -> None:
    client = StubMessagesClient(*blocks)

    assert extractor(client, ledger).extract(DOCUMENT) == replace(CLEAN_EXTRACTION, meta=META)


def test_the_tokens_and_the_measured_latency_reach_meta_and_the_ledger(ledger: Path) -> None:
    client = StubMessagesClient(TEXT, input_tokens=1_501, output_tokens=2_000)

    # Rounded up: a call never shows a latency of zero.
    result = extractor(client, ledger, elapsed_ns=6_000_001).extract(DOCUMENT)

    assert result.meta == ExtractionMeta("model-a", PROMPT_VERSION, 1_501, 2_000, 7)
    call = the_call(ledger)
    assert (call["input_tokens"], call["output_tokens"]) == (1_501, 2_000)
    assert (call["cost_micro_usd"], call["settled"]) == (1_151, True)


@pytest.mark.parametrize(
    ("blocks", "stop_reason"),
    [
        ([TEXT], "max_tokens"),
        ([TEXT], "refusal"),
        ([TEXT], "schema_enforcement_failed"),
        ([THINKING], "end_turn"),
        ([text_block("")], "end_turn"),
        ([], "end_turn"),
    ],
    ids=["cut", "refused", "outside the schema", "only thinking", "empty text", "empty"],
)
def test_a_response_without_a_complete_text_is_incomplete_and_keeps_its_cost(
    blocks: list[SimpleNamespace], stop_reason: str, ledger: Path
) -> None:
    client = StubMessagesClient(*blocks, stop_reason=stop_reason)

    result = extractor(client, ledger).extract(DOCUMENT)

    assert result == ExtractionRejected(RejectionCode.INCOMPLETE, META)
    assert the_call(ledger)["settled"] is True


def test_a_response_outside_the_schema_is_rejected_by_the_shared_check(ledger: Path) -> None:
    approved = text_block(json.dumps(response_of(CLEAN_EXTRACTION) | {"approved": True}))

    result = extractor(StubMessagesClient(approved), ledger).extract(DOCUMENT)

    assert result == ExtractionRejected(RejectionCode.EXTRA_FIELD, META)


def test_the_worst_case_is_reserved_before_the_call(ledger: Path) -> None:
    class Failing(StubMessagesClient):
        def create(self, **request: Any) -> SimpleNamespace:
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


@pytest.mark.parametrize(
    ("budget", "model_id"),
    [(100, "model-a"), (5_000_000, "model-without-price")],
    ids=["over the budget", "no price"],
)
def test_the_guard_stops_the_call_before_the_client_is_used(
    budget: int, model_id: str, ledger: Path
) -> None:
    client = StubMessagesClient(TEXT)

    with pytest.raises(SpendStopped):
        extractor(client, ledger, budget, model_id).extract(DOCUMENT)

    assert client.requests == []
