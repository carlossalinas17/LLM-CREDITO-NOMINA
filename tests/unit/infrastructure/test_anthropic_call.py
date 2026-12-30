"""The paid call shared by the Anthropic adapters, against a stub client: nothing is charged."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.infrastructure.anthropic_call import CompletedCall, MessagesClient, paid_call
from app.infrastructure.spend_guard import SpendGuard, SpendStopped, TokenPrice
from tests.fakes import StubMessagesClient, text_block

REQUEST = {
    "model": "model-a",
    "max_tokens": 16_000,
    "messages": [{"role": "user", "content": "¿Cuál es el tope?"}],
}
THINKING = SimpleNamespace(type="thinking", thinking="El 40%.", signature="s")


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return tmp_path / "spend-ledger.json"


def call(
    client: MessagesClient,
    ledger: Path,
    request: dict[str, Any] = REQUEST,
    elapsed_ns: int = 1_200_000_000,
) -> CompletedCall:
    prices = {
        "model-a": TokenPrice(input=100_000, output=500_000),
        "model-b": TokenPrice(input=200_000, output=1_000_000),
    }
    guard = SpendGuard(ledger, prices, budget_micro_usd=5_000_000, budget_alert="")
    clock = iter([7, 7 + elapsed_ns]).__next__
    return paid_call(client, guard, request, input_margin_tokens=2_000, clock=clock)


def the_call(ledger: Path) -> dict[str, Any]:
    (counted,) = json.loads(ledger.read_text(encoding="utf-8"))["calls"]
    return dict(counted)


def test_the_request_is_sent_unchanged_and_the_answer_comes_with_its_cost(ledger: Path) -> None:
    client = StubMessagesClient(text_block("El 40%."), input_tokens=1_501, output_tokens=2_000)

    completed = call(client, ledger)

    assert completed == CompletedCall("El 40%.", 1_501, 2_000, 1_200)
    assert client.requests == [REQUEST]
    counted = the_call(ledger)
    assert (counted["input_tokens"], counted["output_tokens"]) == (1_501, 2_000)
    assert (counted["cost_micro_usd"], counted["settled"]) == (1_151, True)


@pytest.mark.parametrize(
    ("elapsed_ns", "latency_ms"), [(6_000_000, 6), (6_000_001, 7), (1, 1)], ids=str
)
def test_the_latency_is_the_time_of_the_call_rounded_up(
    elapsed_ns: int, latency_ms: int, ledger: Path
) -> None:
    completed = call(StubMessagesClient(text_block("ok")), ledger, elapsed_ns=elapsed_ns)

    assert completed.latency_ms == latency_ms


@pytest.mark.parametrize(("model_id", "max_tokens"), [("model-a", 16_000), ("model-b", 500)])
def test_the_worst_case_of_the_request_is_reserved_before_the_call(
    model_id: str, max_tokens: int, ledger: Path
) -> None:
    class Watching(StubMessagesClient):
        def create(self, **request: Any) -> Any:
            self.reserved = the_call(ledger)
            return super().create(**request)

    client = Watching(text_block("ok"))
    request = REQUEST | {"model": model_id, "max_tokens": max_tokens}

    call(client, ledger, request)

    assert client.reserved["model_id"] == model_id
    # A token has at least one byte, so the size in bytes is never below the tokens.
    assert client.reserved["input_tokens"] == len(json.dumps(request).encode("utf-8")) + 2_000
    assert client.reserved["output_tokens"] == max_tokens
    assert client.reserved["settled"] is False
    assert the_call(ledger)["settled"] is True


@pytest.mark.parametrize(
    ("blocks", "text"),
    [
        ([THINKING, text_block("primero"), text_block("último")], "último"),
        ([THINKING], None),
        ([text_block("")], None),
        ([], None),
    ],
    ids=["last text", "only thinking", "empty text", "no block"],
)
def test_the_text_is_the_last_one_of_the_response(
    blocks: list[SimpleNamespace], text: str | None, ledger: Path
) -> None:
    assert call(StubMessagesClient(*blocks), ledger).text == text


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_a_response_that_did_not_end_normally_has_no_text_and_keeps_its_cost(
    stop_reason: str, ledger: Path
) -> None:
    client = StubMessagesClient(text_block('{"answer": "El 4'), stop_reason=stop_reason)

    assert call(client, ledger) == CompletedCall(None, 900, 300, 1_200)

    counted = the_call(ledger)
    assert (counted["input_tokens"], counted["output_tokens"]) == (900, 300)
    assert counted["settled"] is True


def test_a_call_that_raises_stays_reserved_at_its_worst_case(ledger: Path) -> None:
    class Failing(StubMessagesClient):
        def create(self, **request: Any) -> Any:
            self.reserved = the_call(ledger)
            raise TimeoutError

    client = Failing()
    with pytest.raises(TimeoutError):
        call(client, ledger)

    # Nobody knows whether it was charged.
    assert the_call(ledger) == client.reserved
    assert client.reserved["settled"] is False


def test_a_model_without_a_price_is_not_called(ledger: Path) -> None:
    client = StubMessagesClient(text_block("ok"))

    with pytest.raises(SpendStopped):
        call(client, ledger, REQUEST | {"model": "model-without-price"})

    assert client.requests == []
    assert not ledger.exists()
