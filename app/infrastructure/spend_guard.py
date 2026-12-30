"""Stop a paid call before it is made when the budget could not cover it.

Every call is counted in a committed ledger, in whole micro-USD. The real backstop is outside:
the AWS budget alert, or the prepaid credit of the Anthropic account. This guard only knows the
calls that went through it.

The ledger only grows and keeps its order, and the file is read again for every step, so the calls
of another command count and are kept. The threads of one process wait for each other. Two processes
do not: if both write in the same instant, one of them can fail, an entry can be lost or the file
can be damaged. A damaged ledger stops every run.
"""

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from pydantic import AwareDatetime, BaseModel, ConfigDict, NonNegativeInt

from app.infrastructure.atomic_file import replace_text

# One lock for the process, because two guards can share a ledger. It is never held during a call.
_LOCK = Lock()


class SpendStopped(Exception):
    """The next call was not made. The message has only model ids, amounts and numbers of calls."""


class CallCapReached(SpendStopped):
    """The next call was not made, because no call is left, whatever money there is."""


class InputTooLong(SpendStopped):
    """The next call was not made, because its price is not known for an input of that size."""


@dataclass(frozen=True, slots=True)
class TokenPrice:
    """Micro-USD per million tokens."""

    input: int
    output: int

    def cost(self, input_tokens: int, output_tokens: int) -> int:
        """Return micro-USD, rounded up: the ledger never shows less than what was spent."""
        return -(-(input_tokens * self.input + output_tokens * self.output) // 1_000_000)


class LedgerCall(BaseModel):
    """One call. Until it is settled, its tokens and its cost are the worst case."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    at: AwareDatetime
    model_id: str
    budget_alert: str
    input_tokens: NonNegativeInt
    output_tokens: NonNegativeInt
    cost_micro_usd: NonNegativeInt
    settled: bool


class _Ledger(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calls: list[LedgerCall]


# By ledger and place: the reservation of the call that this process last settled there. It tells
# two calls of the same instant apart, also when they have a guard each. Used with the lock taken.
_SETTLED: dict[tuple[Path, int], LedgerCall] = {}


def read_ledger(path: Path) -> list[LedgerCall]:
    """Every call counted so far. A damaged ledger raises: it must not be read as nothing spent."""
    return _Ledger.model_validate_json(path.read_bytes()).calls if path.exists() else []


def _total(calls: Iterable[LedgerCall]) -> int:
    return sum(call.cost_micro_usd for call in calls)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SpendGuard:
    def __init__(
        self,
        ledger: Path,
        prices: Mapping[str, TokenPrice],
        budget_micro_usd: int,
        budget_alert: str,
        now: Callable[[], datetime] = _utc_now,
        max_calls: int | None = None,
        max_input_tokens: int | None = None,
    ) -> None:
        self._path = ledger
        self._prices = prices
        self._budget = budget_micro_usd
        self._budget_alert = budget_alert
        self._now = now
        self._max_calls = max_calls
        self._max_input_tokens = max_input_tokens
        # By number of call: its place in the ledger and its reservation.
        self._reserved: dict[int, tuple[int, LedgerCall]] = {}
        with _LOCK:
            read_ledger(ledger)  # a damaged ledger stops the run here, before anything else

    @property
    def spent(self) -> int:
        """Micro-USD of every call in the ledger, those of other runs included."""
        with _LOCK:
            return _total(read_ledger(self._path))

    def reserve(self, model_id: str, max_input_tokens: int, max_output_tokens: int) -> int:
        """Count the worst case of the next call, or raise SpendStopped. Returns its number.

        It is written before the call is made: a call that times out may still be charged.
        """
        price = self._prices.get(model_id)
        if price is None:
            raise SpendStopped(f"{model_id} has no price, so its cost cannot be limited")
        if self._max_input_tokens is not None and max_input_tokens > self._max_input_tokens:
            raise InputTooLong(
                f"the next call could have {max_input_tokens} input tokens and its price is only "
                f"valid up to {self._max_input_tokens} tokens"
            )
        cost = price.cost(max_input_tokens, max_output_tokens)
        with _LOCK:
            calls = read_ledger(self._path)
            self._require_room(calls, cost)
            reserved = LedgerCall(
                at=self._now(),
                model_id=model_id,
                budget_alert=self._budget_alert,
                input_tokens=max_input_tokens,
                output_tokens=max_output_tokens,
                cost_micro_usd=cost,
                settled=False,
            )
            self._write([*calls, reserved])
            number = len(calls)
            while number in self._reserved:  # the ledger lost entries: no two calls share a number
                number += 1
            self._reserved[number] = (len(calls), reserved)
            return number

    def settle(self, call: int, input_tokens: int, output_tokens: int) -> None:
        """Replace the worst case of a reserved call with what it really used.

        The call was paid, so it is in the ledger when this returns. If its reservation is gone, it
        is added at the end, even over the cap or the budget: they stop the next call, not this one.
        """
        place, reserved = self._reserved[call]
        used = {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_micro_usd": self._prices[reserved.model_id].cost(input_tokens, output_tokens),
            "settled": True,
        }
        with _LOCK:
            calls = read_ledger(self._path)
            found = calls[place] if place < len(calls) else None
            if found == reserved:
                calls[place] = reserved.model_copy(update=used)
            elif found and self._is_settled(call, found):
                return
            else:
                place = len(calls)
                calls.append(reserved.model_copy(update=used))
            self._write(calls)
            self._reserved[call] = (place, reserved)
            _SETTLED[self._path, place] = reserved

    def _is_settled(self, call: int, found: LedgerCall) -> bool:
        """Whether the entry at the place of a call is that call, already settled.

        Its time, model and alert are those of the reservation. Two calls of the same instant share
        them, so an entry that this process settled for another call does not count.
        """
        place, reserved = self._reserved[call]
        return (
            found.settled
            and (found.at, found.model_id, found.budget_alert)
            == (reserved.at, reserved.model_id, reserved.budget_alert)
            and _SETTLED.get((self._path, place), reserved) is reserved
        )

    def _require_room(self, calls: Sequence[LedgerCall], cost: int) -> None:
        if self._max_calls is not None and len(calls) >= self._max_calls:
            raise CallCapReached(
                f"{len(calls)} calls are in the ledger and the cap is {self._max_calls} calls, "
                "whatever money is left"
            )
        spent = _total(calls)
        if spent + cost > self._budget:
            raise SpendStopped(
                f"{spent} of {self._budget} micro-USD are spent and the next call could cost {cost}"
            )

    def _write(self, calls: list[LedgerCall]) -> None:
        ledger = _Ledger(calls=calls).model_dump(mode="json")
        replace_text(self._path, json.dumps(ledger, indent=2) + "\n")
