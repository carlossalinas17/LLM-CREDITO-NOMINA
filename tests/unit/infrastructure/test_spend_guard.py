"""The spend guard: what a call may cost is counted before it is made, in whole micro-USD."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.infrastructure.spend_guard import SpendGuard, SpendStopped, TokenPrice
from app.settings import BUDGET_MICRO_USD, MODEL_PRICES

NOW = datetime(2026, 12, 22, 18, 30, tzinfo=UTC)
PRICES = {"profile-a": TokenPrice(input=1_000_000, output=5_000_000)}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "recordings" / "spend-ledger.json"


def guard(path: Path, prices: Mapping[str, TokenPrice] = PRICES) -> SpendGuard:
    return SpendGuard(path, prices, BUDGET_MICRO_USD, budget_alert="demo-alert", now=lambda: NOW)


def spend(path: Path, cost: int) -> None:
    """Make one call of that cost: with these prices an input token is one micro-USD."""
    opened = guard(path)
    opened.settle(opened.reserve("profile-a", cost, 0), cost, 0)


def calls(path: Path) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = json.loads(path.read_text(encoding="utf-8"))["calls"]
    return entries


def test_the_example_of_the_spec_costs_4500_micro_usd() -> None:
    assert PRICES["profile-a"].cost(input_tokens=2_000, output_tokens=500) == 4_500


@pytest.mark.parametrize(("tokens", "cost"), [(0, 0), (1, 1), (10, 1), (11, 2)])
def test_each_call_is_rounded_up(tokens: int, cost: int) -> None:
    # A tenth of a micro-USD per token.
    assert TokenPrice(input=100_000, output=0).cost(tokens, 0) == cost


def test_the_input_and_the_output_are_added_before_rounding() -> None:
    assert TokenPrice(input=100_000, output=500_000).cost(5, 1) == 1


def test_a_call_that_could_pass_the_limit_is_refused_and_leaves_the_ledger_alone(
    path: Path,
) -> None:
    spend(path, 4_990_000)
    before = path.read_bytes()

    with pytest.raises(SpendStopped, match=r"4990000 of 5000000 .* 20000"):
        guard(path).reserve("profile-a", 0, 4_000)

    assert path.read_bytes() == before


def test_a_call_that_reaches_the_limit_exactly_is_allowed(path: Path) -> None:
    spend(path, 4_990_000)

    guard(path).reserve("profile-a", 10_000, 0)

    with pytest.raises(SpendStopped):
        guard(path).reserve("profile-a", 1, 0)


def test_a_profile_without_a_price_is_refused(path: Path) -> None:
    with pytest.raises(SpendStopped, match="profile-b has no price"):
        guard(path).reserve("profile-b", 1, 1)

    assert not path.exists()


def test_a_settled_call_is_kept_with_its_real_cost_and_the_name_of_the_alert(path: Path) -> None:
    opened = guard(path)
    call = opened.reserve("profile-a", 9_000, 16_000)
    opened.settle(call, 2_000, 500)

    assert calls(path) == [
        {
            "at": "2026-12-22T18:30:00Z",
            "budget_alert": "demo-alert",
            "cost_micro_usd": 4_500,
            "input_tokens": 2_000,
            "model_id": "profile-a",
            "output_tokens": 500,
            "settled": True,
        }
    ]
    assert guard(path).spent == 4_500


def test_a_call_whose_end_is_unknown_counts_at_its_worst_case(path: Path) -> None:
    guard(path).reserve("profile-a", 9_000, 16_000)

    (call,) = calls(path)
    assert (call["settled"], call["cost_micro_usd"]) == (False, 89_000)
    assert guard(path).spent == 89_000


def test_a_later_run_adds_to_the_earlier_calls(path: Path) -> None:
    spend(path, 100)
    spend(path, 20)

    assert [call["cost_micro_usd"] for call in calls(path)] == [100, 20]
    assert guard(path).spent == 120


@pytest.mark.parametrize(
    "damage",
    ["", "{}", '{"calls": [{"cost_micro_usd": 5}]}'],
    ids=["empty", "no calls", "incomplete call"],
)
def test_a_damaged_ledger_is_refused_instead_of_read_as_nothing_spent(
    damage: str, path: Path
) -> None:
    path.parent.mkdir()
    path.write_text(damage, encoding="utf-8")

    with pytest.raises(ValidationError):
        guard(path)


def test_a_negative_cost_cannot_add_budget(path: Path) -> None:
    spend(path, 100)
    path.write_text(path.read_text("utf-8").replace("100,", "-100,", 1), encoding="utf-8")

    with pytest.raises(ValidationError):
        guard(path)


def test_the_prices_and_the_budget_are_the_ones_of_the_design() -> None:
    expected = {
        "claude-haiku-5-5": TokenPrice(input=100_000, output=500_000),
        "global.anthropic.claude-haiku-5-5": TokenPrice(input=100_000, output=500_000),
        "us.anthropic.claude-haiku-5-5": TokenPrice(input=110_000, output=550_000),
        "global.anthropic.claude-sonnet-5-6": TokenPrice(input=2_000_000, output=10_000_000),
    }

    assert BUDGET_MICRO_USD == 5 * 1_000_000
    assert expected == MODEL_PRICES
