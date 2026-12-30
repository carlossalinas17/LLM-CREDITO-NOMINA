"""No data of a receipt reaches a log, an error or the audit log, even when a step fails.

The same holds for the text of a policy question, its answer and its quotes.
"""

import hashlib
import logging
import traceback
from collections.abc import Sequence
from pathlib import Path

import pytest

from app.core.analyze_receipt import AnalysisFailed, AnalyzeReceipt
from app.core.answer_question import AnswerFailed, AnswerPolicyQuestion
from app.core.document import DocumentText
from app.core.policy_answer import AnswerDraft, DraftCitation
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, AuditEntry, RejectionCode, TextEmbedder
from app.core.receipt import ExtractionMeta, FieldName, RawExtraction
from app.core.review import Finding
from app.core.validation import default_rules
from app.core.validation.rule import RuleContext
from app.infrastructure.bm25_retriever import Bm25Retriever
from app.infrastructure.dense_retriever import DenseRetriever, embedded_text
from app.infrastructure.embedding_vectors import (
    CommittedEmbedder,
    CommittedThenLocal,
    EmbeddedText,
    VectorStore,
    text_sha256,
)
from app.infrastructure.hybrid_retriever import HybridRetriever
from app.infrastructure.in_memory_audit_log import InMemoryAuditLog
from app.infrastructure.local_embedder import EmbeddingModelUnavailable
from app.settings import CAPACITY_POLICY, PASSAGES_SENT
from tests.fakes import (
    FakeAnswerWriter,
    FakeEmbedder,
    FakeExtractor,
    FakePassageRetriever,
    FakeReader,
)
from tests.receipts import CLEAN_EXTRACTION, CLEAN_RECEIPT, SOURCE_TEXT, printing

CONTENT = b"%PDF synthetic"
DOCUMENT_ID = hashlib.sha256(CONTENT).hexdigest()
CANARIES = (
    "ZUVANDRI",
    "ZUQX850230AB4",
    "ZUQX850230HDFRRL07",
    "10,000.00",
    "1000000",  # the same amount in cents
    "NETO A PAGAR",
)
LEAK = f"{SOURCE_TEXT} {CLEAN_RECEIPT}"


def leaked(text: str) -> list[str]:
    return [canary for canary in CANARIES if canary in text]


class Faulty:
    """Any port or rule, failing with an error that repeats the whole receipt."""

    def read(self, content: bytes) -> DocumentText:
        raise ValueError(LEAK)

    def extract(self, document: DocumentText) -> RawExtraction:
        raise ValueError(LEAK)

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        raise ValueError(LEAK)

    def record(self, entry: AuditEntry) -> None:
        raise ValueError(LEAK)


@pytest.mark.parametrize("step", ["reader", "extractor", "rule", "audit log"])
def test_a_failure_leaves_only_the_document_id_and_the_exception_type(
    step: str, caplog: pytest.LogCaptureFixture
) -> None:
    assert leaked(LEAK) == list(CANARIES)
    use_case = AnalyzeReceipt(
        Faulty() if step == "reader" else FakeReader(DocumentText(SOURCE_TEXT)),
        Faulty() if step == "extractor" else FakeExtractor(CLEAN_EXTRACTION),
        [Faulty()] if step == "rule" else default_rules(),
        CAPACITY_POLICY,
        Faulty() if step == "audit log" else InMemoryAuditLog(),
    )

    with pytest.raises(AnalysisFailed) as failure:
        use_case.execute(CONTENT)

    shown = "".join(traceback.format_exception(failure.value))
    for text in (caplog.text, shown):
        assert DOCUMENT_ID in text
        assert "ValueError" in text
        assert leaked(text) == []
    # The original error, with its message, is not reachable from the one raised.
    assert failure.value.__context__ is None


def test_the_audit_log_of_a_receipt_in_review_holds_none_of_its_data() -> None:
    audit = InMemoryAuditLog()
    use_case = AnalyzeReceipt(
        FakeReader(DocumentText(SOURCE_TEXT)),
        FakeExtractor(printing(FieldName.NET_PAY, "10,000.0O")),
        default_rules(),
        CAPACITY_POLICY,
        audit,
    )

    use_case.execute(CONTENT)

    assert DOCUMENT_ID in repr(audit.entries)
    assert "unparsed_value" in repr(audit.entries)
    assert leaked(repr(audit.entries)) == []


QUESTION = "¿Cuál es el plazo máximo para ZUVANDRI, con RFC ZUQX850230AB4?"
QUESTION_ID = hashlib.sha256(QUESTION.encode()).hexdigest()
META = ExtractionMeta("fake-model", "policy-answer-test", 900, 60, 1_200)
TERM = Passage(16, "Plazo", "El plazo máximo del crédito es de 36 meses.")
CAP = Passage(8, "Tope", "El tope de descuento es 40% del neto a pagar.")
QUOTE = DraftCitation("16", "El plazo máximo del crédito es de 36 meses.")
ANSWER = "Para ZUVANDRI es de 36 meses."
# Personal data first, then plain words of the question, the answer and the quote.
QUESTION_CANARIES = ("ZUQX850230AB4", "ZUVANDRI", "plazo", "máximo", "crédito", "36", "meses")


def leaked_question(text: str) -> list[str]:
    without_id = text.replace(QUESTION_ID, "")
    return [canary for canary in QUESTION_CANARIES if canary in without_id]


@pytest.mark.parametrize(
    ("result", "logged"),
    [
        (AnswerDraft(ANSWER, (QUOTE,), META), "answered, passages=2, citations=1"),
        (AnswerDraft(None, (), META), "not_in_policy:no_answer_found, passages=2, citations=0"),
        (
            AnswerDraft(f"{ANSWER} Son 12.", (QUOTE, QUOTE), META),
            "withheld:unsupported_number, passages=2, citations=2",
        ),
        (
            AnswerRejected(RejectionCode.MALFORMED, META),
            "withheld:invalid_response, passages=2, citations=0",
        ),
        (None, "not_in_policy:nothing_retrieved, passages=0, citations=0"),
    ],
)
def test_a_question_is_logged_by_its_hash_its_outcome_and_its_counts(
    result: AnswerDraft | AnswerRejected | None, logged: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    retrieved = () if result is None else (TERM, CAP)
    use_case = AnswerPolicyQuestion(FakePassageRetriever(*retrieved), FakeAnswerWriter(result))

    use_case.execute(QUESTION)

    assert caplog.messages == [f"question {QUESTION_ID}: {logged}"]
    assert leaked_question(caplog.text) == []


class FaultyAnswer:
    """The retriever or the writer, failing with an error that repeats all it was given."""

    def retrieve(self, question: str) -> Sequence[Passage]:
        raise ValueError(f"{question} {ANSWER} {QUOTE}")

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft:
        raise ValueError(f"{question} {ANSWER} {QUOTE}")


@pytest.mark.parametrize("step", ["retriever", "writer"])
def test_a_failed_question_leaves_only_its_hash_and_the_exception_type(
    step: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    assert leaked_question(f"{QUESTION} {ANSWER} {QUOTE}") == list(QUESTION_CANARIES)
    use_case = AnswerPolicyQuestion(
        FaultyAnswer() if step == "retriever" else FakePassageRetriever(TERM),
        FaultyAnswer(),
    )

    with pytest.raises(AnswerFailed) as failure:
        use_case.execute(QUESTION)

    assert caplog.messages == [f"question {QUESTION_ID} failed: ValueError"]
    assert leaked_question(caplog.text) == []
    # The traceback shows source lines too, so only the personal data is searched there.
    shown = "".join(traceback.format_exception(failure.value))
    assert f"question {QUESTION_ID} failed: ValueError" in shown
    assert leaked(shown) == []
    assert failure.value.__context__ is None


EMBEDDING_MODEL = "fake-embedding-model@1"
CLAUSE_VECTORS = {TERM: (0.6, 0.8), CAP: (1.0, 0.0)}
QUESTION_VECTOR = (0.123457, 0.654321)


class NotInstalled:
    def embed(self, text: str) -> Sequence[float]:
        raise EmbeddingModelUnavailable


def committed_clauses(path: Path) -> CommittedEmbedder:
    """The clauses have a committed vector, and QUESTION does not."""
    store = VectorStore(path)
    store.replace_all(
        EmbeddedText(
            model_id=EMBEDDING_MODEL,
            subject=f"clause:{passage.id}",
            text_sha256=text_sha256(embedded_text(passage)),
            vector=vector,
        )
        for passage, vector in CLAUSE_VECTORS.items()
    )
    return CommittedEmbedder(store, EMBEDDING_MODEL)


def hybrid(clauses: CommittedEmbedder, questions: TextEmbedder) -> HybridRetriever:
    document = tuple(CLAUSE_VECTORS)
    lexical = Bm25Retriever(document, PASSAGES_SENT)
    # BM25 alone would answer with one clause, so its result cannot pass for the hybrid one.
    assert lexical.retrieve(QUESTION) == (TERM,)
    dense = DenseRetriever(document, clauses, questions, PASSAGES_SENT)
    return HybridRetriever((lexical, dense), PASSAGES_SENT)


def test_a_new_question_is_embedded_locally_and_its_vector_is_neither_logged_nor_stored(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    clauses = committed_clauses(tmp_path / "embeddings.jsonl")
    before = (tmp_path / "embeddings.jsonl").read_bytes()
    model = FakeEmbedder({QUESTION: QUESTION_VECTOR})
    writer = FakeAnswerWriter(AnswerDraft(ANSWER, (QUOTE,), META))
    use_case = AnswerPolicyQuestion(hybrid(clauses, CommittedThenLocal(clauses, model)), writer)

    use_case.execute(QUESTION)

    assert model.texts == [QUESTION]
    assert writer.requests == [(QUESTION, (CAP, TERM))]  # both clauses: the hybrid, not BM25
    assert caplog.messages == [f"question {QUESTION_ID}: answered, passages=2, citations=1"]
    assert [file.name for file in tmp_path.iterdir()] == ["embeddings.jsonl"]
    assert (tmp_path / "embeddings.jsonl").read_bytes() == before


@pytest.mark.parametrize(
    ("in_the_evaluation", "error_type"),
    [(True, "VectorMissing"), (False, "EmbeddingModelUnavailable")],
)
def test_a_question_without_a_vector_nor_a_model_fails_before_the_llm_is_called(
    in_the_evaluation: bool, error_type: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    clauses = committed_clauses(tmp_path / "embeddings.jsonl")
    questions = clauses if in_the_evaluation else CommittedThenLocal(clauses, NotInstalled())
    use_case = AnswerPolicyQuestion(hybrid(clauses, questions), FakeAnswerWriter(None))

    with pytest.raises(AnswerFailed) as failure:
        use_case.execute(QUESTION)

    assert failure.value.error_type == error_type
    assert caplog.messages == [f"question {QUESTION_ID} failed: {error_type}"]
    shown = "".join(traceback.format_exception(failure.value))
    assert leaked(shown) == []
    assert failure.value.__context__ is None
