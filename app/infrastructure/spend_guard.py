"""Stop a paid call before it is made when the budget could not cover it.

Every call is counted in a committed ledger, in whole micro-USD. The real backstop is outside:
the AWS budget alert, or the prepaid credit of the Anthropic account. This guard only knows the
calls that went through it.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, NonNegativeInt

from app.infrastructure.atomic_file import replace_text


class SpendStopped(Exception):
    """The next call was not made. The message has model ids and amounts of money spent only."""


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


def read_ledger(path: Path) -> list[LedgerCall]:
    """Every call counted so far. A damaged ledger raises: it must not be read as nothing spent."""
    return _Ledger.model_validate_json(path.read_bytes()).calls if path.exists() else []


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
    ) -> None:
        self._path = ledger
        self._prices = prices
        self._budget = budget_micro_usd
        self._budget_alert = budget_alert
        self._now = now
        self._calls = read_ledger(ledger)

    @property
    def spent(self) -> int:
        """Micro-USD of every call in the ledger, those of earlier runs included."""
        return sum(call.cost_micro_usd for call in self._calls)

    def reserve(self, model_id: str, max_input_tokens: int, max_output_tokens: int) -> int:
        """Count the worst case of the next call, or raise SpendStopped. Returns its number.

        It is written before the call is made: a call that times out may still be charged.
        """
        price = self._prices.get(model_id)
        if price is None:
            raise SpendStopped(f"{model_id} has no price, so its cost cannot be limited")
        cost = price.cost(max_input_tokens, max_output_tokens)
        if self.spent + cost > self._budget:
            raise SpendStopped(
                f"{self.spent} of {self._budget} micro-USD are spent "
                f"and the next call could cost {cost}"
            )
        self._calls.append(
            LedgerCall(
                at=self._now(),
                model_id=model_id,
                budget_alert=self._budget_alert,
                input_tokens=max_input_tokens,
                output_tokens=max_output_tokens,
                cost_micro_usd=cost,
                settled=False,
            )
        )
        self._write()
        return len(self._calls) - 1

    def settle(self, call: int, input_tokens: int, output_tokens: int) -> None:
        """Replace the worst case of a reserved call with what it really used."""
        reserved = self._calls[call]
        used = {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_micro_usd": self._prices[reserved.model_id].cost(input_tokens, output_tokens),
            "settled": True,
        }
        self._calls[call] = reserved.model_copy(update=used)
        self._write()

    def _write(self) -> None:
        ledger = _Ledger(calls=self._calls).model_dump(mode="json")
        replace_text(self._path, json.dumps(ledger, indent=2) + "\n")
