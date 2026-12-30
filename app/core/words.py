"""Printed text folded or reduced to words, to compare it without case or accents."""

import re
import unicodedata

_WORD = re.compile(r"[A-Z0-9]+")


def folded(text: str) -> str:
    """Lower the case and drop the accents. Everything else stays."""
    return _unaccented(text).lower()


def folded_words(text: str) -> list[str]:
    """Split into uppercase words without accents. Anything else separates words."""
    return _WORD.findall(_unaccented(text).upper())


def _unaccented(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))
