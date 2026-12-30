"""When a source text prints a fragment. Shared by receipt evidence and policy quotes."""

import re
import unicodedata

# Digit groups joined by a comma or a point are one number, whatever the script.
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def normalized_text(text: str) -> str:
    """Ignore the Unicode form and the whitespace, never case or accents."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def prints(text: str, fragment: str) -> bool:
    """Tell whether the text holds the fragment without cutting a number short.

    A plain substring test would find 1,000.00 inside a printed 11,000.00.
    """
    inside_a_number = {
        position
        for number in NUMBER.finditer(text)
        for position in range(number.start() + 1, number.end())
    }
    start = text.find(fragment)
    while start >= 0:
        if inside_a_number.isdisjoint((start, start + len(fragment))):
            return True
        start = text.find(fragment, start + 1)
    return False
