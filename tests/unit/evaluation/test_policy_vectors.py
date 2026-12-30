"""The named check of the committed vectors, and how the local command writes them again."""

import hashlib
import json
import math
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.infrastructure.dense_retriever import embedded_text
from app.infrastructure.embedding_vectors import VectorStore, text_sha256
from app.infrastructure.local_embedder import EmbeddingModelUnavailable, TextTooLong
from app.settings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_ID
from eval.corpus.build import DATA_DIR
from eval.policy_questions import load_policy, load_questions, load_trial_questions
from eval.policy_vectors import VectorFailed, require_current_vectors, write_vectors

type Line = dict[str, Any]


class LongEmbedder:
    """Makes vectors with the configured length from a hash of the text, and keeps the texts."""

    def __init__(self, fails_on: str | None = None, error: type[Exception] = TextTooLong) -> None:
        self.texts: list[str] = []
        self._fails_on = fails_on
        self._error = error

    def embed(self, text: str) -> Sequence[float]:
        if text == self._fails_on:
            raise self._error
        self.texts.append(text)
        digest = hashlib.sha256(text.encode()).digest()
        return [digest[n % len(digest)] / 256 for n in range(EMBEDDING_DIMENSIONS)]


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A copy of the policy and the questions, with the vectors of every text."""
    source = DATA_DIR / "policy"
    ignored = shutil.ignore_patterns("embeddings.jsonl")
    shutil.copytree(source, tmp_path / "policy", ignore=ignored)
    write_vectors(tmp_path, store(tmp_path), LongEmbedder())
    return tmp_path


def file_of(data: Path) -> Path:
    return data / "policy" / "embeddings.jsonl"


def store(data: Path) -> VectorStore:
    return VectorStore(file_of(data))


def lines_of(data: Path) -> dict[str, str]:
    lines = file_of(data).read_text(encoding="utf-8").splitlines()
    return {json.loads(line)["subject"]: line for line in lines}


def change(data: Path, subject: str, edit: Callable[[Line], object]) -> None:
    """Edit one line of the file by hand, or delete it when nothing is left of it."""
    lines = {name: json.loads(line) for name, line in lines_of(data).items()}
    edit(lines[subject])
    text = "".join(f"{json.dumps(line)}\n" for line in lines.values() if line)
    file_of(data).write_text(text, encoding="utf-8")


def replace_in(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")


def failure_of(data: Path) -> str:
    with pytest.raises(VectorFailed) as failure:
        require_current_vectors(data, store(data))
    return str(failure.value)


def test_every_clause_and_every_question_has_a_vector_of_its_exact_text(data: Path) -> None:
    lines = {subject: json.loads(line) for subject, line in lines_of(data).items()}

    expected = {f"clause:{clause.number}": embedded_text(clause) for clause in load_policy(data)}
    expected |= {f"question:{one.id}": one.text for one in load_questions(data)}
    expected |= {f"trial:{one.id}": one.text for one in load_trial_questions(data)}
    assert len(expected) == 44
    assert {name: line["text_sha256"] for name, line in lines.items()} == {
        name: text_sha256(text) for name, text in expected.items()
    }
    assert {line["model_id"] for line in lines.values()} == {EMBEDDING_MODEL_ID}
    require_current_vectors(data, store(data))


def test_an_edited_clause_is_named_as_stale(data: Path) -> None:
    replace_in(data / "policy" / "politica-credito.md", "a un monto mensual", "a un monto anual")

    assert failure_of(data) == "stale vector of clause 9"


def test_an_edited_heading_makes_the_clause_stale_too(data: Path) -> None:
    replace_in(data / "policy" / "politica-credito.md", "### 16. Plazo del", "### 16. Plazos del")

    assert failure_of(data) == "stale vector of clause 16"


def test_an_edited_question_is_named_as_stale(data: Path) -> None:
    replace_in(data / "policy" / "questions.json", "tasa de interés anual?", "tasa anual?")

    assert failure_of(data) == "stale vector of question Q05"


@pytest.mark.parametrize(
    ("subject", "name"),
    [("clause:20", "clause 20"), ("question:Q12", "question Q12"), ("trial:T3", "trial T3")],
)
def test_a_subject_without_a_vector_is_named_as_missing(
    data: Path, subject: str, name: str
) -> None:
    change(data, subject, dict.clear)

    assert failure_of(data) == f"missing vector of {name}"


def test_a_vector_of_another_model_is_stale(data: Path) -> None:
    change(data, "trial:T1", lambda line: line.update(model_id="another-model@1"))

    assert failure_of(data) == "stale vector of trial T1"


@pytest.mark.parametrize(
    "vector",
    [
        [0.5] * (EMBEDDING_DIMENSIONS - 1),
        [0.5] * (EMBEDDING_DIMENSIONS + 1),
        [],
        [0.0] * EMBEDDING_DIMENSIONS,
        [0.5] * (EMBEDDING_DIMENSIONS - 1) + [math.nan],
        [math.inf] + [0.5] * (EMBEDDING_DIMENSIONS - 1),
        [-math.inf] + [0.5] * (EMBEDDING_DIMENSIONS - 1),
    ],
    ids=["short", "long", "empty", "zeros", "NaN", "Infinity", "-Infinity"],
)
def test_a_malformed_vector_is_named_and_is_embedded_again(data: Path, vector: list[float]) -> None:
    before = file_of(data).read_bytes()
    change(data, "question:Q08", lambda line: line.update(vector=vector))
    assert failure_of(data) == "malformed vector of question Q08"
    embedder = LongEmbedder()

    assert write_vectors(data, store(data), embedder) == (1, 43)

    assert embedder.texts == [
        "A una persona le pagan cada semana. ¿El resultado se expresa por mes?"
    ]
    assert file_of(data).read_bytes() == before


def test_a_file_that_cannot_be_parsed_fails_as_a_whole_until_it_is_deleted(data: Path) -> None:
    before = file_of(data).read_bytes()
    file_of(data).write_bytes(before[:-20])
    with pytest.raises(ValidationError) as failure:
        store(data)
    assert not any(name in str(failure.value) for name in ("clause", "question", "trial"))

    file_of(data).unlink()

    assert write_vectors(data, store(data), LongEmbedder()) == (44, 0)
    assert file_of(data).read_bytes() == before


def test_nothing_is_embedded_when_every_vector_is_current(data: Path) -> None:
    before = file_of(data).read_bytes()
    embedder = LongEmbedder()

    assert write_vectors(data, store(data), embedder) == (0, 44)

    assert embedder.texts == []
    assert file_of(data).read_bytes() == before


def test_only_the_changed_text_is_embedded_and_the_other_lines_are_the_same(data: Path) -> None:
    before = lines_of(data)
    # A valid line keeps its numbers, even when this embedder would give others.
    change(data, "clause:1", lambda line: line.update(vector=[0.25] * EMBEDDING_DIMENSIONS))
    edited = lines_of(data)["clause:1"]
    replace_in(data / "policy" / "politica-credito.md", "a un monto mensual", "a un monto anual")
    embedder = LongEmbedder()

    assert write_vectors(data, store(data), embedder) == (1, 43)

    after = lines_of(data)
    assert [text.split(".")[0] for text in embedder.texts] == [
        "Periodo del cálculo La capacidad de descuento corresponde al periodo de pago del recibo, "
        "sea semanal, quincenal o de otra duración"
    ]
    assert {name for name in after if after[name] != before[name]} == {"clause:1", "clause:9"}
    assert after["clause:1"] == edited
    require_current_vectors(data, store(data))


def test_every_vector_is_made_again_with_another_model(data: Path) -> None:
    text = file_of(data).read_text(encoding="utf-8")
    file_of(data).write_text(
        text.replace(EMBEDDING_MODEL_ID, "another-model@1"), encoding="utf-8", newline="\n"
    )

    assert write_vectors(data, store(data), LongEmbedder()) == (44, 0)
    assert file_of(data).read_text(encoding="utf-8") == text


def test_a_line_that_no_text_needs_is_dropped(data: Path) -> None:
    before = file_of(data).read_bytes()
    unused = lines_of(data)["clause:20"].replace("clause:20", "clause:21")
    with file_of(data).open("a", encoding="utf-8") as file:
        file.write(f"{unused}\n")
    assert "clause:21" in lines_of(data)

    write_vectors(data, store(data), LongEmbedder())

    assert file_of(data).read_bytes() == before


def test_a_text_over_the_limit_is_named_and_the_file_is_not_written(data: Path) -> None:
    file_of(data).unlink()
    questions = {one.id: one.text for one in load_trial_questions(data)}

    with pytest.raises(VectorFailed) as failure:
        write_vectors(data, store(data), LongEmbedder(fails_on=questions["T4"]))

    assert str(failure.value) == "text too long for the vector of trial T4"
    assert not file_of(data).exists()


def test_a_model_that_fails_midway_leaves_the_file_as_it_was(data: Path) -> None:
    change(data, "clause:1", dict.clear)
    before = file_of(data).read_bytes()
    clause = embedded_text(load_policy(data)[0])

    with pytest.raises(EmbeddingModelUnavailable):
        write_vectors(data, store(data), LongEmbedder(clause, EmbeddingModelUnavailable))

    assert file_of(data).read_bytes() == before


def test_a_model_with_another_length_writes_nothing(data: Path) -> None:
    class ShortEmbedder:
        def embed(self, text: str) -> Sequence[float]:
            return (0.6, 0.8)

    file_of(data).unlink()

    with pytest.raises(VectorFailed, match="malformed vector of clause 1"):
        write_vectors(data, store(data), ShortEmbedder())

    assert not file_of(data).exists()
