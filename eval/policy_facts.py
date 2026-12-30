"""Tell whether a text states a fact, without an LLM as judge."""

import re
from collections.abc import Sequence

from app.core.evidence import NUMBER
from app.core.words import folded

# A number is one token, so 40 is never found inside 140 or 40.5.
_TOKEN = re.compile(rf"{NUMBER.pattern}|%|[^\W\d_]+")


def states(text: str, variants: Sequence[str]) -> bool:
    """Whether any variant is in the text as a run of whole numbers, percent signs and words.

    Case, accents, spacing and punctuation do not matter.
    """
    tokens = _tokens(text)
    return any(_contains(tokens, _tokens(variant)) for variant in variants)


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(folded(text))


def _contains(tokens: Sequence[str], run: Sequence[str]) -> bool:
    if not run:
        return False
    starts = range(len(tokens) - len(run) + 1)
    return any(tokens[start : start + len(run)] == run for start in starts)
