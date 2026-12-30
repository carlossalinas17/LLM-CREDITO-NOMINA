"""A policy answer: the draft the model wrote, and the three outcomes an analyst can get."""

from dataclasses import dataclass
from enum import StrEnum

from app.core.policy_document import Passage
from app.core.receipt import ExtractionMeta

NOT_IN_POLICY_MESSAGE = "No se encontró la respuesta en la política."
WITHHELD_MESSAGE = (
    "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento."
)


@dataclass(frozen=True, slots=True)
class DraftCitation:
    """A citation exactly as the model wrote it."""

    passage_id: str
    quote: str


@dataclass(frozen=True, slots=True)
class AnswerDraft:
    """What the model returned, unchecked. A null answer means that it found none."""

    answer: str | None
    citations: tuple[DraftCitation, ...]
    meta: ExtractionMeta


@dataclass(frozen=True, slots=True)
class Citation:
    """A quote that its passage prints. Whether it supports the answer is not checked."""

    passage: Passage
    quote: str


class NotInPolicyCause(StrEnum):
    NOTHING_RETRIEVED = "nothing_retrieved"  # the LLM was not called
    NO_ANSWER_FOUND = "no_answer_found"


class WithheldAnswerReason(StrEnum):
    INVALID_RESPONSE = "invalid_response"
    NO_CITATION = "no_citation"
    UNKNOWN_PASSAGE = "unknown_passage"
    QUOTE_NOT_FOUND = "quote_not_found"
    UNSUPPORTED_NUMBER = "unsupported_number"


@dataclass(frozen=True, slots=True)
class Answered:
    """An answer whose citations and numbers passed every check."""

    text: str
    citations: tuple[Citation, ...]


@dataclass(frozen=True, slots=True)
class NotInPolicy:
    cause: NotInPolicyCause

    @property
    def message(self) -> str:
        return NOT_IN_POLICY_MESSAGE


@dataclass(frozen=True, slots=True)
class AnswerWithheld:
    """The model answered, but a check failed. The rejected answer is not kept here."""

    reason: WithheldAnswerReason

    @property
    def message(self) -> str:
        return WITHHELD_MESSAGE


type PolicyOutcome = Answered | NotInPolicy | AnswerWithheld
