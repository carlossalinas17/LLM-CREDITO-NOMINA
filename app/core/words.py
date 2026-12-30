"""Printed text reduced to words, to compare it with a fixed list."""

import re
import unicodedata

_WORD = re.compile(r"[A-Z0-9]+")


def folded_words(text: str) -> list[str]:
    """Split into uppercase words without accents. Anything else separates words."""
    decomposed = unicodedata.normalize("NFKD", text)
    unaccented = "".join(char for char in decomposed if not unicodedata.combining(char))
    return _WORD.findall(unaccented.upper())
