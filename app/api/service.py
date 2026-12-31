"""What the demo offers, without the web: its samples, its questions and, in a local mode, what
the viewer uploads or asks."""

import json
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.composition import (
    Approval,
    answer_store,
    answering_retriever,
    anthropic_answer_writer,
    anthropic_extractor,
    policy_retriever,
    receipt_analysis,
    recording_store,
    replay_answer_writer,
    replay_extractor,
    spend_guard,
)
from app.core.analyze_receipt import AnalysisFailed, AnalyzeReceipt, ReceiptAnalysis
from app.core.answer_question import AnswerFailed, AnswerPolicyQuestion, PolicyAnswer
from app.core.policy_answer import AnswerWithheld, WithheldAnswerReason
from app.core.review import ReviewReason
from app.infrastructure.cfdi_xml_reader import read_cfdi
from app.infrastructure.embedding_vectors import VectorMissing
from app.infrastructure.local_embedder import EmbeddingModelUnavailable, TextTooLong
from app.infrastructure.pdf_text_reader import page_count
from app.infrastructure.replay_extractor import RecordingMissing
from app.infrastructure.spend_guard import CallCapReached, InputTooLong, SpendStopped
from app.settings import (
    DEMO_SAMPLES,
    EXTRACTION_PROVIDER,
    MAX_PDF_BYTES,
    MAX_PDF_PAGES,
    MAX_QUESTION_CHARS,
    MAX_XML_BYTES,
    SAMPLES_WITH_XML,
    ErrorCode,
    Origin,
)

# By the type of the error, which is all that a use case keeps of one: its message could repeat
# what was sent.
_NOT_RECORDED = {
    RecordingMissing.__name__: ErrorCode.NO_RECORDING,
    VectorMissing.__name__: ErrorCode.NO_RECORDING,
}
# These are raised before the call. Any other error in the live mode is a failed call: it may have
# been paid, also when what failed was to write in the ledger what it cost.
_NOT_CALLED = {
    CallCapReached.__name__: ErrorCode.CALL_CAP_REACHED,
    SpendStopped.__name__: ErrorCode.BUDGET_REACHED,
    EmbeddingModelUnavailable.__name__: ErrorCode.EMBEDDING_MODEL_MISSING,
    TextTooLong.__name__: ErrorCode.QUESTION_TOO_LONG_FOR_MODEL,
    InputTooLong.__name__: ErrorCode.INPUT_TOO_LONG,
}

# A sample with one of these reasons gives no values, because its file or its recording is damaged.
_DAMAGED = {
    ReviewReason.UNREADABLE_DOCUMENT,
    ReviewReason.NO_READABLE_TEXT,
    ReviewReason.EXTRACTION_REJECTED,
    ReviewReason.REFERENCE_UNREADABLE,
}
_INVALID_ANSWER = AnswerWithheld(WithheldAnswerReason.INVALID_RESPONSE)

# Letters and symbols that are drawn as nothing: the Hangul fillers and the blank Braille pattern.
_BLANK = frozenset("\u115f\u1160\u3164\uffa0\u2800")


class RequestRefused(Exception):
    """The demo gives no result, for a reason that has its own code. It repeats no input."""

    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code)
        self.code = code


class SamplesMissing(Exception):
    """A listed sample has no file. The message is written to be shown to who started the demo."""


class NotReady(Exception):
    """A listed item cannot be answered from the data of the demo. It names the item only."""


@dataclass(frozen=True, slots=True)
class UseCases:
    """The two use cases, over the same source of replies."""

    receipts: AnalyzeReceipt
    questions: AnswerPolicyQuestion


class DemoService:
    """What is listed is answered by `replay` in every mode, so it never makes a real call.

    What the viewer uploads or asks is answered by `live`, if there is one.
    """

    def __init__(self, data_dir: Path, replay: UseCases, live: UseCases | None = None) -> None:
        self._corpus = data_dir / "corpus"
        self._replay = replay
        # Who answers what the viewer uploads or asks.
        self._open, self._origin = (live, Origin.LIVE) if live else (replay, Origin.RECORDED)
        self.questions = _listed_questions(data_dir)

    def analyze_sample(self, sample_id: str) -> tuple[ReceiptAnalysis, Origin]:
        if sample_id not in DEMO_SAMPLES:  # before it is part of a path
            raise RequestRefused(ErrorCode.UNKNOWN_ITEM)
        content = (self._corpus / f"{sample_id}.pdf").read_bytes()
        reference = None
        if sample_id in SAMPLES_WITH_XML:
            reference = read_cfdi((self._corpus / f"{sample_id}.xml").read_bytes())
        return self._replay.receipts.execute(content, reference), Origin.RECORDED

    def answer_listed(self, question_id: str) -> tuple[PolicyAnswer, Origin]:
        if question_id not in self.questions:
            raise RequestRefused(ErrorCode.UNKNOWN_ITEM)
        return self._replay.questions.execute(self.questions[question_id]), Origin.RECORDED

    def analyze_upload(self, pdf: bytes, xml: bytes | None) -> tuple[ReceiptAnalysis, Origin]:
        """Without real calls, only a receipt whose text was recorded before has a result."""
        _check_limits(pdf, xml)
        reference = None if xml is None else read_cfdi(xml)
        try:
            return self._open.receipts.execute(pdf, reference), self._origin
        except AnalysisFailed as failure:
            code = self._code_of(failure.error_type)
            if code is None:
                raise
        raise RequestRefused(code)

    def answer_free(self, question: str) -> tuple[PolicyAnswer, Origin]:
        """Without real calls, only a question that was recorded before has a result."""
        if not _has_visible_text(question) or len(question) > MAX_QUESTION_CHARS:
            raise RequestRefused(ErrorCode.QUESTION_LENGTH)
        try:
            return self._open.questions.execute(question), self._origin
        except AnswerFailed as failure:
            code = self._code_of(failure.error_type)
            if code is None:
                raise
        raise RequestRefused(code)

    def self_check(self) -> None:
        """Answer everything that is listed once, from the recordings. Any error means that the
        data is not complete or not valid."""
        if not self.questions:
            raise NotReady("no question is listed")
        for sample_id in DEMO_SAMPLES:
            analysis, _ = self.analyze_sample(sample_id)
            if _DAMAGED.intersection(finding.reason for finding in analysis.outcome.findings):
                raise NotReady(f"the sample {sample_id} cannot be answered")
        for question_id in self.questions:
            answer, _ = self.answer_listed(question_id)
            if answer.meta is None or answer.outcome == _INVALID_ANSWER:
                raise NotReady(f"the question {question_id} cannot be answered")

    def _code_of(self, error_type: str) -> ErrorCode | None:
        """Why there is no result, or None when the error was not expected."""
        if self._origin is Origin.LIVE:
            return _NOT_CALLED.get(error_type, ErrorCode.LIVE_CALL_FAILED)
        return _NOT_RECORDED.get(error_type)


def _listed_questions(data_dir: Path) -> Mapping[str, str]:
    """The text of each frozen question by its id. What is expected of it is not shown."""
    questions = json.loads((data_dir / "policy" / "questions.json").read_bytes())
    return {question["id"]: question["text"] for question in questions}


def _has_visible_text(text: str) -> bool:
    """Whether any character is drawn by itself: not a space, a control, a format or a mark."""
    return any(unicodedata.category(char)[0] not in "ZCM" and char not in _BLANK for char in text)


def _check_limits(pdf: bytes, xml: bytes | None) -> None:
    """The sizes go first, so PDFium never opens a file that is too large."""
    if len(pdf) > MAX_PDF_BYTES:
        raise RequestRefused(ErrorCode.PDF_TOO_LARGE)
    if xml is not None and len(xml) > MAX_XML_BYTES:
        raise RequestRefused(ErrorCode.XML_TOO_LARGE)
    pages = page_count(pdf)  # None: not a PDF, which is a result in review and not an error
    if pages is not None and pages > MAX_PDF_PAGES:
        raise RequestRefused(ErrorCode.TOO_MANY_PAGES)


def demo_service(data_dir: Path, approval: Approval | None = None) -> DemoService:
    """The service that answers from the committed recordings. Without `approval` it holds no
    provider.

    Git ignores the files of the samples, so they are checked here, for whoever starts the demo.
    """
    names = [f"{sample_id}.pdf" for sample_id in DEMO_SAMPLES]
    names += [f"{sample_id}.xml" for sample_id in sorted(SAMPLES_WITH_XML)]
    missing = [name for name in names if not (data_dir / "corpus" / name).is_file()]
    if missing:
        raise SamplesMissing(
            f"the samples cannot be shown without these files: {', '.join(missing)}. "
            "To generate them, run: uv run python -m eval corpus"
        )
    extractor = replay_extractor(recording_store(data_dir), EXTRACTION_PROVIDER)
    writer = replay_answer_writer(answer_store(data_dir), EXTRACTION_PROVIDER)
    # Only the committed vectors: a new question is an error, with or without the local model.
    questions = AnswerPolicyQuestion(policy_retriever(data_dir), writer)
    replay = UseCases(receipt_analysis(extractor), questions)
    return DemoService(data_dir, replay, _live(data_dir, approval) if approval else None)


def _live(data_dir: Path, approval: Approval) -> UseCases:
    """The use cases that spend. Their calls are only counted: nothing here records a reply."""
    guard = spend_guard(data_dir, approval)
    writer = anthropic_answer_writer(guard, approval.provider)
    questions = AnswerPolicyQuestion(answering_retriever(data_dir), writer)
    return UseCases(receipt_analysis(anthropic_extractor(guard)), questions)
