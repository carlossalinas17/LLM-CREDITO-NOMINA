"""The credit policy as passages: each numbered clause is one unit to retrieve and cite."""

import re
from dataclasses import dataclass
from itertools import batched

from app.core.evidence import normalized_text

MAX_CLAUSE_WORDS = 80

_CLAUSE_HEADING = re.compile(r"^### ([0-9]+)\. (.+)$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Passage:
    """One clause. Line wrapping and line endings of the document are not part of it."""

    number: int
    heading: str
    text: str

    @property
    def id(self) -> str:
        return str(self.number)


class PolicyMalformed(Exception):
    """The document cannot be divided into citable clauses."""

    def __init__(self, number: int, problem: str) -> None:
        super().__init__(f"clause {number} {problem}")


def parse_policy(markdown: str) -> tuple[Passage, ...]:
    """Split at each `### <number>. <heading>` line. Text before the first one is ignored.

    The word limit applies to the text of a clause, without its heading.
    """
    _, *parts = _CLAUSE_HEADING.split(markdown)
    passages: dict[int, Passage] = {}
    for number, heading, body in batched(parts, 3):
        passage = Passage(int(number), normalized_text(heading), normalized_text(body))
        if passage.number in passages:
            raise PolicyMalformed(passage.number, "is repeated")
        if not passage.text:
            raise PolicyMalformed(passage.number, "has no text")
        if len(passage.text.split()) > MAX_CLAUSE_WORDS:
            raise PolicyMalformed(passage.number, f"has more than {MAX_CLAUSE_WORDS} words")
        passages[passage.number] = passage
    return tuple(passages.values())
