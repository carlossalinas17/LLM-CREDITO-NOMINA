"""Committed vectors: what is written, how one is found, and what happens without one."""

import hashlib
import logging
import math
import traceback
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.infrastructure.dense_retriever import ExactCosineIndex
from app.infrastructure.embedding_vectors import (
    CommittedEmbedder,
    CommittedThenLocal,
    EmbeddedText,
    VectorMissing,
    VectorStore,
    text_sha256,
)
from app.infrastructure.local_embedder import EmbeddingModelUnavailable
from tests.fakes import FakeEmbedder

MODEL = "fake-embedding-model@1"
CLAUSE = "Tope El tope es 40%."
QUESTION = "¿Cuánto me prestan?"
CLAUSE_HASH = hashlib.sha256(CLAUSE.encode()).hexdigest()
QUESTION_HASH = hashlib.sha256(QUESTION.encode()).hexdigest()

CLAUSE_VECTOR = EmbeddedText(
    model_id=MODEL, subject="clause:2", text_sha256=CLAUSE_HASH, vector=(0.6, 0.8)
)
QUESTION_VECTOR = EmbeddedText(
    model_id=MODEL, subject="question:Q01", text_sha256=QUESTION_HASH, vector=(1.0, 0.0)
)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "policy" / "embeddings.jsonl"


def written(path: Path, *vectors: EmbeddedText) -> VectorStore:
    VectorStore(path).replace_all(vectors)
    return VectorStore(path)


def test_a_text_is_identified_by_the_hash_of_exactly_that_text() -> None:
    assert text_sha256(QUESTION) == QUESTION_HASH
    assert text_sha256(f"{QUESTION} ") != QUESTION_HASH


def test_the_file_has_one_line_per_subject_in_order_with_six_decimals(path: Path) -> None:
    long = CLAUSE_VECTOR.model_copy(update={"vector": (0.12345649, -1 / 3)})

    written(path, QUESTION_VECTOR, long)

    assert path.read_bytes().decode() == (
        f'{{"model_id": "{MODEL}", "subject": "clause:2", '
        f'"text_sha256": "{CLAUSE_HASH}", "vector": [0.123456, -0.333333]}}\n'
        f'{{"model_id": "{MODEL}", "subject": "question:Q01", '
        f'"text_sha256": "{QUESTION_HASH}", "vector": [1.0, 0.0]}}\n'
    )


def test_what_was_read_is_written_again_to_the_same_bytes(path: Path) -> None:
    long = CLAUSE_VECTOR.model_copy(update={"vector": (2 / 3, 1e-6)})
    store = written(path, long, QUESTION_VECTOR)
    first = path.read_bytes()
    read = [store.of_subject("question:Q01"), store.of_subject("clause:2")]

    store.replace_all(vector for vector in read if vector is not None)

    assert path.read_bytes() == first
    assert first.count(b"\n") == 2


def test_a_vector_is_found_by_its_subject_and_by_its_model_and_text(path: Path) -> None:
    store = written(path, CLAUSE_VECTOR, QUESTION_VECTOR)

    assert store.of_subject("clause:2") == CLAUSE_VECTOR
    assert store.of_subject("clause:9") is None
    assert store.find(MODEL, QUESTION_HASH) == QUESTION_VECTOR
    assert store.find("another-model", QUESTION_HASH) is None
    assert store.find(MODEL, text_sha256("otra")) is None


def test_a_missing_file_is_read_as_empty_and_is_not_created(path: Path) -> None:
    assert VectorStore(path).of_subject("clause:2") is None
    assert not path.exists()


@pytest.mark.parametrize(
    "line",
    [
        "ZUQX850230AB4",
        '{"subject": "ZUQX850230AB4"}',
        CLAUSE_VECTOR.model_dump_json().replace("0.6", '"ZUQX850230AB4"'),
        CLAUSE_VECTOR.model_dump_json().replace("{", '{"note": "ZUQX850230AB4", '),
    ],
    ids=["not JSON", "missing fields", "not a number", "extra field"],
)
def test_a_damaged_line_fails_the_whole_file_without_its_values(path: Path, line: str) -> None:
    written(path, QUESTION_VECTOR)
    path.write_text(f"{path.read_text(encoding='utf-8')}{line}\n", encoding="utf-8")

    with pytest.raises(ValidationError) as failure:
        VectorStore(path)

    assert "ZUQX850230AB4" not in "".join(traceback.format_exception(failure.value))


def test_the_committed_vector_of_a_text_is_returned(path: Path) -> None:
    embedder = CommittedEmbedder(written(path, CLAUSE_VECTOR, QUESTION_VECTOR), MODEL)

    assert embedder.embed(CLAUSE) == (0.6, 0.8)
    assert embedder.embed(QUESTION) == (1.0, 0.0)


@pytest.mark.parametrize(
    ("model_id", "text"),
    [(MODEL, "¿Y el plazo?"), (MODEL, f"{QUESTION} "), ("fake-embedding-model@2", QUESTION)],
    ids=["another question", "another space", "another model"],
)
def test_without_a_vector_of_this_text_and_model_only_the_hash_is_reported(
    path: Path, model_id: str, text: str
) -> None:
    embedder = CommittedEmbedder(written(path, QUESTION_VECTOR), model_id)

    with pytest.raises(VectorMissing) as failure:
        embedder.embed(text)

    assert str(failure.value) == f"text {text_sha256(text)}: no committed vector"


def test_the_local_model_is_asked_only_without_a_committed_vector(
    path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    store = written(path, QUESTION_VECTOR)
    before = path.read_bytes()
    local = FakeEmbedder({"¿Y el plazo?": (0.0, 1.0)})
    embedder = CommittedThenLocal(CommittedEmbedder(store, MODEL), local)

    assert embedder.embed(QUESTION) == (1.0, 0.0)
    assert local.texts == []
    assert embedder.embed("¿Y el plazo?") == (0.0, 1.0)
    assert embedder.embed("¿Y el plazo?") == (0.0, 1.0)

    assert local.texts == ["¿Y el plazo?", "¿Y el plazo?"]  # asked again: nothing was kept
    assert store.find(MODEL, text_sha256("¿Y el plazo?")) is None
    assert path.read_bytes() == before
    assert caplog.messages == []


def test_a_model_that_is_not_available_is_an_error_that_does_not_repeat_the_text(
    path: Path,
) -> None:
    class NotInstalled:
        def embed(self, text: str) -> tuple[float, ...]:
            raise EmbeddingModelUnavailable

    embedder = CommittedThenLocal(CommittedEmbedder(VectorStore(path), MODEL), NotInstalled())

    with pytest.raises(EmbeddingModelUnavailable) as failure:
        embedder.embed(QUESTION)

    assert str(failure.value) == "the embedding model is not installed or cannot run"
    assert failure.value.__context__ is None


def test_a_number_that_is_not_finite_is_read_and_never_compared(path: Path) -> None:
    """The file is not refused, so that a check can name the clause or the question."""
    written(path, CLAUSE_VECTOR)
    path.write_text(path.read_text(encoding="utf-8").replace("0.6", "NaN"), encoding="utf-8")

    read = VectorStore(path).of_subject("clause:2")

    assert read is not None
    assert math.isnan(read.vector[0])
    with pytest.raises(ValueError, match="no direction"):
        ExactCosineIndex({"2": read.vector})


def test_only_the_vectors_given_are_kept(path: Path) -> None:
    store = written(path, CLAUSE_VECTOR, QUESTION_VECTOR)

    store.replace_all([QUESTION_VECTOR])

    for kept in (store, VectorStore(path)):
        assert kept.of_subject("question:Q01") == QUESTION_VECTOR
        assert kept.of_subject("clause:2") is None
        assert kept.find(MODEL, CLAUSE_HASH) is None


def test_the_store_answers_with_the_rounded_numbers_that_it_wrote(path: Path) -> None:
    store = VectorStore(path)

    store.replace_all([CLAUSE_VECTOR.model_copy(update={"vector": (1 / 3, 2 / 3)})])

    assert CommittedEmbedder(store, MODEL).embed(CLAUSE) == (0.333333, 0.666667)
    assert CommittedEmbedder(VectorStore(path), MODEL).embed(CLAUSE) == (0.333333, 0.666667)


def test_a_repeated_subject_has_one_vector_however_it_is_looked_for(path: Path) -> None:
    earlier = CLAUSE_VECTOR.model_copy(update={"text_sha256": text_sha256("Tope anterior")})

    store = written(path, earlier, CLAUSE_VECTOR)

    assert store.of_subject("clause:2") == CLAUSE_VECTOR
    assert store.find(MODEL, earlier.text_sha256) is None
    assert path.read_text(encoding="utf-8").count("\n") == 1


def test_a_text_that_is_not_valid_unicode_has_no_vector_instead_of_another_error(
    path: Path,
) -> None:
    with pytest.raises(VectorMissing):
        CommittedEmbedder(written(path, QUESTION_VECTOR), MODEL).embed("plazo \ud800")
