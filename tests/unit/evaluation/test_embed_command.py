"""The command that writes the committed vectors, with a stub in place of the model."""

import shutil
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from app.infrastructure.embedding_vectors import VectorStore
from app.infrastructure.local_embedder import EmbeddingModel
from app.settings import EMBEDDING_DIMENSIONS
from eval.__main__ import main
from eval.corpus.build import DATA_DIR
from eval.policy_vectors import require_current_vectors
from tests.fakes import StubEmbeddingModel


class LongModel(StubEmbeddingModel):
    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        for vector in super().embed(documents):
            yield [*vector, *[0.0] * (EMBEDDING_DIMENSIONS - len(vector))]


@pytest.fixture
def data(tmp_path: Path) -> Path:
    ignored = shutil.ignore_patterns("embeddings.jsonl")
    shutil.copytree(DATA_DIR / "policy", tmp_path / "policy", ignore=ignored)
    return tmp_path


def file_of(data: Path) -> Path:
    return data / "policy" / "embeddings.jsonl"


def test_the_vectors_are_written_and_then_kept(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    downloads: list[bool] = []

    def load(download: bool = False) -> EmbeddingModel:
        downloads.append(download)
        return LongModel()

    monkeypatch.setattr("app.composition.embedding_model", load)

    assert main(["embed"], data) == 0
    assert capsys.readouterr() == ("44 vectors embedded, 0 kept\n", "")
    require_current_vectors(data, VectorStore(file_of(data)))
    first = file_of(data).read_bytes()

    assert main(["embed"], data) == 0
    assert capsys.readouterr() == ("0 vectors embedded, 44 kept\n", "")
    assert file_of(data).read_bytes() == first
    assert downloads == [True]  # once, and only this command may download the model


def test_without_the_model_only_the_type_of_the_error_is_shown(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def load(download: bool = False) -> EmbeddingModel:
        raise ImportError("No module named 'fastembed'")

    monkeypatch.setattr("app.composition.embedding_model", load)

    assert main(["embed"], data) == 1

    assert capsys.readouterr() == ("", "error: EmbeddingModelUnavailable\n")
    assert not file_of(data).exists()


def test_a_text_that_does_not_fit_is_named(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    policy = data / "policy" / "politica-credito.md"
    text = policy.read_text(encoding="utf-8")
    policy.write_text(text.replace("Se redactó para", "Se redactó 1 2 3 4 5 6 7 8 para"), "utf-8")
    monkeypatch.setattr("app.composition.EMBEDDING_INPUT_TOKENS", 30)
    monkeypatch.setattr("app.composition.embedding_model", lambda download=False: LongModel(30))

    assert main(["embed"], data) == 1

    assert capsys.readouterr() == ("", "error: text too long for the vector of clause 1\n")


def test_a_file_that_cannot_be_parsed_stops_the_command(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("app.composition.embedding_model", lambda download=False: LongModel())
    file_of(data).write_text("not JSON\n", encoding="utf-8")

    assert main(["embed"], data) == 1

    assert capsys.readouterr() == ("", "error: ValidationError\n")
    assert file_of(data).read_text(encoding="utf-8") == "not JSON\n"
