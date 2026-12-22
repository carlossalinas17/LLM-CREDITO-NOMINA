"""Money in integer cents: exact parsing and one explicit rounding."""

import re
from dataclasses import dataclass
from typing import Self

_BASIS_POINTS_PER_UNIT = 10_000

# [0-9] instead of \d, which also matches digits of other scripts.
_AMOUNT = re.compile(
    r"\$?"
    r"(?P<units>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    r"(?:\.(?P<decimals>[0-9]{1,2}))?"
)


@dataclass(frozen=True, slots=True)
class Money:
    """An amount in integer cents. It never holds or produces a float."""

    cents: int

    @classmethod
    def from_text(cls, printed: str) -> Self | None:
        """Convert a printed amount exactly, or return None when it needs review.

        Nothing is rounded or guessed: a sign, a third decimal or misplaced
        separators give None.
        """
        match = _AMOUNT.fullmatch(printed)
        if match is None:
            return None
        units = match["units"].replace(",", "")
        decimals = (match["decimals"] or "").ljust(2, "0")
        return cls(int(units + decimals))

    def times_basis_points(self, basis_points: int) -> Self:
        """Multiply by a rate, rounding once, half away from zero."""
        product = self.cents * basis_points
        # Round the magnitude: flooring a negative product would send its ties toward zero.
        magnitude = (abs(product) + _BASIS_POINTS_PER_UNIT // 2) // _BASIS_POINTS_PER_UNIT
        return type(self)(magnitude if product >= 0 else -magnitude)
