"""The answer writer against a stub client: no test here can reach a real service."""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.policy_answer import AnswerDraft, DraftCitation
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.answer_schema import (
    ANSWER_PROMPT_VERSION,
    ANSWER_SCHEMA,
    SYSTEM_PROMPT,
    user_message,
)
from app.infrastructure.anthropic_answer_writer import AnthropicAnswerWriter
from app.infrastructure.anthropic_call import MessagesClient
from app.infrastructure.spend_guard import SpendGuard, SpendStopped, TokenPrice
from app.settings import ANSWER_MODEL_IDS, BUDGET_MICRO_USD, MODEL_PRICES, Provider
from tests.fakes import StubMessagesClient, text_block

QUESTION = "¿Cuál es el plazo máximo?"
CAP = Passage(8, "Tope", "El tope de descuento es 40% del neto a pagar.")
TERM = Passage(16, "Plazo", "El plazo máximo del crédito es de 36 meses.")
CITATION = {"passage_id": "16", "quote": "El plazo máximo del crédito es de 36 meses."}
RESPONSE: dict[str, Any] = {"answer": "Es de 36 meses.", "citations": [CITATION]}
TEXT = text_block(json.dumps(RESPONSE))
META = ExtractionMeta("model-a", ANSWER_PROMPT_VERSION, 900, 300, 1_200)
PRICES = {"model-a": TokenPrice(input=100_000, output=500_000)}


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return tmp_path / "spend-ledger.json"


def writer(
    client: MessagesClient, ledger: Path, model_id: str = "model-a", max_output_tokens: int = 16_000
) -> AnthropicAnswerWriter:
    return AnthropicAnswerWriter(
        client,
        SpendGuard(ledger, PRICES, BUDGET_MICRO_USD, budget_alert=""),
        model_id,
        max_output_tokens,
        input_margin_tokens=2_000,
        clock=iter([7, 7 + 1_200_000_000]).__next__,
    )


def calls(ledger: Path) -> list[dict[str, Any]]:
    return list(json.loads(ledger.read_text(encoding="utf-8"))["calls"])


def test_the_request_has_the_documented_shape_and_nothing_else(ledger: Path) -> None:
    client = StubMessagesClient(TEXT)

    writer(client, ledger).write(QUESTION, (CAP, TERM))

    # Equal, not "contains": no sampling parameter, thinking, tool or prefill may be sent.
    assert client.requests == [
        {
            "model": "model-a",
            "max_tokens": 16_000,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_message(QUESTION, (CAP, TERM))}],
            "output_config": {
                "effort": "low",
                "format": {"type": "json_schema", "schema": ANSWER_SCHEMA},
            },
        }
    ]


def test_an_answer_becomes_a_draft_with_the_whole_cost_of_its_call(ledger: Path) -> None:
    draft = writer(StubMessagesClient(TEXT), ledger).write(QUESTION, (CAP, TERM))

    citation = DraftCitation("16", "El plazo máximo del crédito es de 36 meses.")
    assert draft == AnswerDraft("Es de 36 meses.", (citation,), META)
    (call,) = calls(ledger)
    assert (call["input_tokens"], call["output_tokens"], call["settled"]) == (900, 300, True)


@pytest.mark.parametrize(
    ("block", "stop_reason", "code"),
    [
        (TEXT, "max_tokens", RejectionCode.INCOMPLETE),
        (TEXT, "refusal", RejectionCode.INCOMPLETE),
        (text_block(""), "end_turn", RejectionCode.INCOMPLETE),
        (text_block("Es de 36 meses."), "end_turn", RejectionCode.MALFORMED),
        (
            text_block(json.dumps(RESPONSE | {"approved": True})),
            "end_turn",
            RejectionCode.EXTRA_FIELD,
        ),
    ],
    ids=["cut", "refused", "empty", "prose", "extra field"],
)
def test_a_response_outside_the_contract_is_rejected_and_keeps_its_cost(
    block: SimpleNamespace, stop_reason: str, code: RejectionCode, ledger: Path
) -> None:
    client = StubMessagesClient(block, stop_reason=stop_reason)

    assert writer(client, ledger).write(QUESTION, (TERM,)) == AnswerRejected(code, META)

    (call,) = calls(ledger)
    assert (call["cost_micro_usd"], call["settled"]) == (240, True)


def test_what_the_receipts_spent_counts_and_stops_the_call(ledger: Path) -> None:
    """USD 4.99 of the USD 5 are spent, and the question could cost a little over USD 0.02."""
    receipts = SpendGuard(
        ledger, PRICES, BUDGET_MICRO_USD, "", now=lambda: datetime(2026, 12, 30, tzinfo=UTC)
    )
    receipts.settle(receipts.reserve("model-a", 0, 1), 0, 9_980_000)
    assert receipts.spent == 4_990_000
    before = ledger.read_bytes()
    client = StubMessagesClient(TEXT)

    with pytest.raises(SpendStopped, match="4990000 of 5000000 micro-USD are spent"):
        writer(client, ledger, max_output_tokens=40_000).write(QUESTION, (TERM,))

    assert client.requests == []
    assert ledger.read_bytes() == before


def test_a_model_without_a_price_is_not_called(ledger: Path) -> None:
    client = StubMessagesClient(TEXT)

    with pytest.raises(SpendStopped, match="model-b has no price"):
        writer(client, ledger, model_id="model-b").write(QUESTION, (TERM,))

    assert client.requests == []
    assert not ledger.exists()


def test_only_the_anthropic_api_answers_and_its_model_has_a_price() -> None:
    assert ANSWER_MODEL_IDS == {Provider.ANTHROPIC: "claude-haiku-5-5"}
    assert ANSWER_MODEL_IDS[Provider.ANTHROPIC] in MODEL_PRICES
