"""How the arithmetic rules read a total."""

from app.core.money import Money
from app.core.receipt import ExtractedField


def cents_of(total: ExtractedField[Money]) -> int | None:
    """An absent total counts as zero; a printed one that did not parse gives None."""
    if total.is_absent:
        return 0
    return None if total.value is None else total.value.cents
