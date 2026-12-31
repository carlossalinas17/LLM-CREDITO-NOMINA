"""The JSON that the demo returns: codes for a program, and labels in Spanish for the viewer."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.capacity import WithheldReason
from app.core.identifiers import IdentifierProblem
from app.core.receipt import FieldName
from app.core.review import ReviewReason, ReviewStatus
from app.settings import Mode, Origin


class _Result(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OriginResult(_Result):
    code: Origin
    label: str


class ReasonResult(_Result):
    code: ReviewReason | IdentifierProblem | WithheldReason
    message: str


class ReadValue(_Result):
    """A value as the LLM returned it, with the fragment it came from."""

    value: str | None
    evidence: str | None


class ReadLine(_Result):
    """A line as the LLM returned it. Only a deduction has a SAT code."""

    sat_code: str | None
    concept: str | None
    amount: str | None
    evidence: str | None


class DecisionResult(_Result):
    """What the rules decided. Every field in review has at least one reason, and one that is
    absent was not printed and did not have to be."""

    status: Literal["accepted", "in_review", "absent"]
    reasons: tuple[ReasonResult, ...]


class FieldLabel(_Result):
    name: FieldName
    label: str


class ValueField(FieldLabel):
    read: ReadValue
    decision: DecisionResult


class LinesField(FieldLabel):
    lines: tuple[ReadLine, ...]
    decision: DecisionResult


class CalculatedCapacity(_Result):
    """Amounts in integer cents, of the pay period of the receipt."""

    status: Literal["calculated"] = "calculated"
    amount_cents: int
    loans_cents: int
    cap_basis_points: int


class WithheldCapacity(_Result):
    """It has no amount, so nobody can read it as zero."""

    status: Literal["withheld"] = "withheld"
    reasons: tuple[ReasonResult, ...]
    fields: tuple[FieldLabel, ...]  # the required fields in review


class ModelCall(_Result):
    """What the call cost when it was made, which is not now when the reply is recorded."""

    model_id: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class ReceiptResult(_Result):
    origin: OriginResult
    document_id: str  # SHA-256 of the file
    status: ReviewStatus
    receipt_reasons: tuple[ReasonResult, ...]  # those that concern the whole receipt
    fields: tuple[ValueField | LinesField, ...]
    capacity: Annotated[CalculatedCapacity | WithheldCapacity, Field(discriminator="status")]
    model: ModelCall | None  # None: the model was not called


class CitationResult(_Result):
    """A quote that its clause prints, beside the whole clause."""

    clause_number: int
    clause_heading: str
    clause_text: str
    quote: str


class PolicyResult(_Result):
    """One of three outcomes. Only an answer that passed the checks has a text and citations."""

    origin: OriginResult
    question_id: str  # SHA-256 of the question
    outcome: Literal["answered", "not_in_policy", "withheld"]
    message: str | None  # None: there is an answer
    answer: str | None
    citations: tuple[CitationResult, ...]
    model: ModelCall | None  # None: the model was not called


class InputLimits(_Result):
    pdf_bytes: int
    pdf_pages: int
    xml_bytes: int
    question_chars: int


class SampleItem(_Result):
    id: str
    label: str


class QuestionItem(_Result):
    id: str
    text: str


class CatalogResult(_Result):
    """What the demo offers in its mode. The server enforces it, whatever is shown."""

    mode: Mode
    mode_label: str
    upload: bool
    free_text: bool
    limits: InputLimits
    samples: tuple[SampleItem, ...]
    questions: tuple[QuestionItem, ...]


class HealthResult(_Result):
    """The demo can answer everything it lists. It says nothing about where it runs."""

    status: Literal["ok"] = "ok"
    mode: Mode
    commit: str


class QuestionRequest(BaseModel):
    """What is sent to ask a question. Its length is checked later, to say what the limit is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str

    @field_validator("question")
    @classmethod
    def _can_be_sent(cls, question: str) -> str:
        """JSON can hold half of a character, which no model can be asked about."""
        question.encode()  # its error is a ValueError, so the request is not valid
        return question
