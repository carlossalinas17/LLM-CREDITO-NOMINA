"""The spend guard: what a call may cost is counted before it is made, in whole micro-USD."""

import json
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock

import pytest
from pydantic import ValidationError

from app.infrastructure import spend_guard
from app.infrastructure.atomic_file import replace_text
from app.infrastructure.spend_guard import (
    CallCapReached,
    InputTooLong,
    SpendGuard,
    SpendStopped,
    TokenPrice,
)
from app.settings import BUDGET_MICRO_USD, DATA_DIR, MODEL_PRICES
from tests.ledger import write_ledger

NOW = datetime(2026, 12, 22, 18, 30, tzinfo=UTC)
PRICES = {"profile-a": TokenPrice(input=1_000_000, output=5_000_000)}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "recordings" / "spend-ledger.json"


def guard(path: Path, prices: Mapping[str, TokenPrice] = PRICES) -> SpendGuard:
    return SpendGuard(path, prices, BUDGET_MICRO_USD, budget_alert="demo-alert", now=lambda: NOW)


def capped(path: Path, now: Callable[[], datetime] = lambda: NOW) -> SpendGuard:
    """The guard of Milestone 3: the 61 calls of the earlier ones and 30 more."""
    return SpendGuard(path, PRICES, BUDGET_MICRO_USD, "demo-alert", now, max_calls=91)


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


@pytest.mark.parametrize(("settled", "unsettled"), [(91, 0), (61, 30), (0, 91), (92, 0)])
def test_the_cap_of_calls_stops_the_next_one_with_money_left(
    settled: int, unsettled: int, path: Path
) -> None:
    write_ledger(path, settled, unsettled)
    before = path.read_bytes()
    assert capped(path).spent < 1_000_000

    with pytest.raises(CallCapReached, match=rf"^{settled + unsettled} calls .* cap is 91 calls"):
        capped(path).reserve("profile-a", 1, 0)

    assert path.read_bytes() == before


def test_the_last_call_of_the_cap_is_allowed_and_its_reservation_counts(path: Path) -> None:
    write_ledger(path, settled=60, unsettled=30)
    opened = capped(path)

    assert opened.reserve("profile-a", 1, 0) == 90

    with pytest.raises(CallCapReached):
        opened.reserve("profile-a", 1, 0)
    assert len(calls(path)) == 91


def test_the_commands_take_the_cap_for_a_stop_of_the_guard() -> None:
    assert issubclass(CallCapReached, SpendStopped)


def test_without_a_cap_only_the_money_stops_a_call(path: Path) -> None:
    write_ledger(path, settled=91)
    opened = guard(path)

    assert opened.reserve("profile-a", BUDGET_MICRO_USD - 9_100, 0) == 91

    with pytest.raises(SpendStopped) as stopped:
        opened.reserve("profile-a", 1, 0)
    assert type(stopped.value) is SpendStopped


def test_the_money_still_stops_a_call_under_the_cap(path: Path) -> None:
    write_ledger(path, settled=61)

    with pytest.raises(SpendStopped, match="6100 of 5000000 micro-USD are spent") as stopped:
        capped(path).reserve("profile-a", BUDGET_MICRO_USD, 0)
    assert type(stopped.value) is SpendStopped


# A price is valid up to a number of input tokens. Past it, the ledger would show too little.


def test_a_call_too_long_for_its_price_is_refused_and_leaves_the_ledger_alone(path: Path) -> None:
    spend(path, 20)
    before = path.read_bytes()
    opened = SpendGuard(path, PRICES, BUDGET_MICRO_USD, "demo-alert", max_input_tokens=100)

    with pytest.raises(InputTooLong, match=r"101 input tokens .* 100 tokens"):
        opened.reserve("profile-a", 101, 0)

    assert path.read_bytes() == before
    assert opened.reserve("profile-a", 100, 0) == 1


def test_the_commands_take_a_call_that_is_too_long_for_a_stop_of_the_guard() -> None:
    assert issubclass(InputTooLong, SpendStopped)


# Another command, or another part of the app, uses the same ledger.


def test_a_call_added_between_a_reservation_and_its_settlement_is_kept_and_counted(
    path: Path,
) -> None:
    app = capped(path)
    call = app.reserve("profile-a", 9_000, 0)
    spend(path, 20)

    app.settle(call, 100, 0)

    assert [(kept["cost_micro_usd"], kept["settled"]) for kept in calls(path)] == [
        (100, True),
        (20, True),
    ]
    assert app.spent == 120


def test_a_call_added_after_the_app_started_counts_toward_the_cap(path: Path) -> None:
    write_ledger(path, settled=89)
    app = capped(path)
    spend(path, 20)

    assert app.reserve("profile-a", 1, 0) == 90

    with pytest.raises(CallCapReached):
        app.reserve("profile-a", 1, 0)
    assert [kept["cost_micro_usd"] for kept in calls(path)] == [100] * 89 + [20, 1]


def test_what_another_command_spent_counts_toward_the_budget(path: Path) -> None:
    app = guard(path)
    spend(path, 4_990_000)

    with pytest.raises(SpendStopped, match=r"4990000 of 5000000 .* 20000"):
        app.reserve("profile-a", 20_000, 0)
    assert app.spent == 4_990_000


def test_a_settlement_leaves_an_entry_that_is_already_settled(path: Path) -> None:
    app = capped(path)
    call = app.reserve("profile-a", 9_000, 0)
    (reserved,) = calls(path)
    settled = {**reserved, "settled": True, "input_tokens": 7, "cost_micro_usd": 7}
    path.write_text(json.dumps({"calls": [settled]}), encoding="utf-8")
    before = path.read_bytes()

    app.settle(call, 100, 0)

    assert path.read_bytes() == before


# The ledger was changed by hand during a call, for example with `git checkout`.


def test_a_paid_call_is_counted_when_the_ledger_was_reverted_during_it(path: Path) -> None:
    spend(path, 100)
    before = path.read_bytes()
    app = SpendGuard(path, PRICES, 1_000, "demo-alert", now=lambda: NOW)
    call = app.reserve("profile-a", 800, 0)
    path.write_bytes(before)

    app.settle(call, 700, 0)

    assert [kept["cost_micro_usd"] for kept in calls(path)] == [100, 700]
    with pytest.raises(SpendStopped, match=r"800 of 1000 .* 800"):
        app.reserve("profile-a", 800, 0)


@pytest.mark.parametrize(
    "found",
    [
        [],
        [{"at": "2026-12-22T18:30:01Z"}],
        [{"at": "2026-12-22T18:30:01Z", "settled": True}, {"at": "2026-12-22T18:30:02Z"}],
        [{"input_tokens": 8_000, "cost_micro_usd": 8_000}],
    ],
    ids=["removed", "call of another command", "two of them", "another call of that instant"],
)
def test_a_paid_call_without_its_reservation_is_added_after_the_others(
    found: list[dict[str, object]], path: Path
) -> None:
    app = capped(path)
    call = app.reserve("profile-a", 9_000, 0)
    (reserved,) = calls(path)
    entries = [{**reserved, **changes} for changes in found]
    path.write_text(json.dumps({"calls": entries}), encoding="utf-8")
    paid = {**reserved, "settled": True, "input_tokens": 100, "cost_micro_usd": 100}

    app.settle(call, 100, 0)
    assert calls(path) == [*entries, paid]

    app.settle(call, 100, 0)
    assert calls(path) == [*entries, paid], "the same call was counted twice"


def test_a_paid_call_is_counted_even_over_the_cap(path: Path) -> None:
    write_ledger(path, settled=90)
    app = capped(path)
    call = app.reserve("profile-a", 9_000, 0)
    write_ledger(path, settled=91)

    app.settle(call, 20, 0)

    assert [kept["cost_micro_usd"] for kept in calls(path)] == [100] * 91 + [20]
    with pytest.raises(CallCapReached, match=r"^92 calls"):
        app.reserve("profile-a", 1, 0)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)], ids=["in order", "in reverse"])
@pytest.mark.parametrize("reverted_after", [1, 2])
@pytest.mark.parametrize("guards", [1, 2])
def test_two_paid_calls_of_the_same_instant_are_both_counted_after_a_revert(
    guards: int, reverted_after: int, order: tuple[int, int], path: Path
) -> None:
    spend(path, 100)
    before = path.read_bytes()
    app = capped(path)
    apps = [app, app if guards == 1 else capped(path)]
    paid = []
    for reservations, opened in enumerate(apps, start=1):
        paid.append(opened.reserve("profile-a", 800, 0))
        if reservations == reverted_after:
            path.write_bytes(before)

    for position in order:
        apps[position].settle(paid[position], 700 + position, 0)

    first, *others = [(kept["cost_micro_usd"], kept["settled"]) for kept in calls(path)]
    assert first == (100, True)
    assert sorted(others) == [(700, True), (701, True)]


def test_the_earlier_calls_of_the_committed_ledger_are_written_back_as_they_were(
    path: Path,
) -> None:
    # Read with universal newlines: Git may have changed them.
    committed = (DATA_DIR / "recordings" / path.name).read_text(encoding="utf-8")
    path.parent.mkdir()
    path.write_text(committed, encoding="utf-8")
    opened = guard(path)

    opened.settle(opened.reserve("profile-a", 9_000, 0), 100, 0)

    earlier = committed.removesuffix("\n  ]\n}\n")
    assert earlier != committed
    assert path.read_text(encoding="utf-8").startswith(f"{earlier},\n    {{")


# Simultaneous requests to the app.


class WatchedLock:
    """A real lock that says when a thread finds it taken."""

    def __init__(self, found_taken: Event) -> None:
        self._lock = Lock()
        self._found_taken = found_taken

    def __enter__(self) -> None:
        if self._lock.locked():
            self._found_taken.set()
        self._lock.acquire()

    def __exit__(self, *error: object) -> None:
        self._lock.release()


type During[Result] = Callable[[SpendGuard], Result]


def reserve_with[Result](
    path: Path, during: During[Result], monkeypatch: pytest.MonkeyPatch
) -> tuple[int | str, Result]:
    """Run `during` when a reservation has passed its checks and has not been written yet.

    The guard asks for the time at that point, and there it waits until the other thread has found
    the lock taken, or has finished because nothing made it wait. So the order is always the same,
    and the limits of 10 seconds only stop a test that would never end.
    """
    checked, other_arrived = Event(), Event()
    monkeypatch.setattr(spend_guard, "_LOCK", WatchedLock(other_arrived))

    def pause_once() -> datetime:
        if not checked.is_set():
            checked.set()
            assert other_arrived.wait(10), "the other thread neither waited nor finished"
        return NOW

    app = capped(path, now=pause_once)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(reserve, app)
        assert checked.wait(10)
        second = pool.submit(during, app)
        second.add_done_callback(lambda _: other_arrived.set())
        return first.result(10), second.result(10)


def reserve(opened: SpendGuard) -> int | str:
    try:
        return opened.reserve("profile-a", 50, 0)
    except CallCapReached:
        return "cap reached"


BOTH_GUARDS = pytest.mark.parametrize(
    "second_guard",
    [lambda app, path: app, lambda app, path: capped(path)],
    ids=["same guard", "its own guard"],
)
type SecondGuard = Callable[[SpendGuard, Path], SpendGuard]


@BOTH_GUARDS
def test_two_requests_for_the_last_call_make_one_reservation(
    second_guard: SecondGuard, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_ledger(path, settled=90)

    outcomes = reserve_with(path, lambda app: reserve(second_guard(app, path)), monkeypatch)

    assert outcomes == (90, "cap reached")
    assert len(calls(path)) == 91


@BOTH_GUARDS
def test_two_requests_under_the_cap_are_both_written(
    second_guard: SecondGuard, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_ledger(path, settled=61)

    outcomes = reserve_with(path, lambda app: reserve(second_guard(app, path)), monkeypatch)

    assert outcomes == (61, 62)
    assert [kept["cost_micro_usd"] for kept in calls(path)] == [100] * 61 + [50, 50]


def test_a_settlement_during_a_reservation_is_not_lost(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    earlier = capped(path)
    call = earlier.reserve("profile-a", 9_000, 0)

    reserve_with(path, lambda app: earlier.settle(call, 100, 0), monkeypatch)

    assert [(kept["cost_micro_usd"], kept["settled"]) for kept in calls(path)] == [
        (100, True),
        (50, False),
    ]


def test_what_is_spent_includes_the_reservation_that_is_being_written(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_ledger(path, settled=1)

    assert reserve_with(path, lambda app: app.spent, monkeypatch) == (1, 150)


@pytest.mark.parametrize(
    ("reverted", "expected"), [(False, [100, 200]), (True, [50, 100, 200])], ids=["kept", "added"]
)
def test_a_call_paid_while_another_is_settled_is_not_lost(
    reverted: bool, expected: list[int], path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The settlement stops when it has read the ledger and is about to replace it.

    As in `reserve_with`, it goes on when the other thread found the lock taken or has finished.
    """
    app = capped(path)
    call = app.reserve("profile-a", 9_000, 0)
    if reverted:
        path.unlink()
        spend(path, 50)
    about_to_write, other_arrived = Event(), Event()
    monkeypatch.setattr(spend_guard, "_LOCK", WatchedLock(other_arrived))

    def pause_once(target: Path, text: str) -> None:
        if not about_to_write.is_set():
            about_to_write.set()
            assert other_arrived.wait(10), "the other thread neither waited nor finished"
        replace_text(target, text)

    monkeypatch.setattr(spend_guard, "replace_text", pause_once)
    with ThreadPoolExecutor(2) as pool:
        settling = pool.submit(app.settle, call, 100, 0)
        assert about_to_write.wait(10)
        other = pool.submit(spend, path, 200)
        other.add_done_callback(lambda _: other_arrived.set())
        settling.result(10)
        other.result(10)

    assert [kept["cost_micro_usd"] for kept in calls(path)] == expected
