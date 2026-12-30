"""The committed vectors against the real model. Never in CI: run with the group and `-m embed`.

`uv run --isolated --locked --group embed pytest -m embed --no-cov`, after `python -m eval embed`.
"""

import hashlib
import json
import socket
from pathlib import Path

import pytest

from app.infrastructure.dense_retriever import DenseRetriever
from app.infrastructure.embedding_vectors import VectorStore
from app.infrastructure.hybrid_retriever import HybridRetriever
from app.infrastructure.local_embedder import LocalEmbedder
from app.settings import (
    EMBEDDING_MODEL_FILES,
    EMBEDDING_MODEL_REPOSITORY,
    EMBEDDING_MODEL_REVISION,
    PASSAGES_SENT,
)
from eval.corpus.build import DATA_DIR
from eval.policy_questions import load_policy, load_questions
from eval.policy_vectors import write_vectors
from eval.wiring import local_embedder, policy_retrievers, vector_store

pytestmark = pytest.mark.embed

WEIGHTS_SHA256 = "634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99"

# The difference was exactly 0 on the machine that made the file. Another processor may give other
# last decimals.
TOLERANCE = 1e-4


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> LocalEmbedder:
    """The model of an earlier download: it must work without a connection."""
    pytest.importorskip("fastembed")

    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    return local_embedder()


def test_the_weights_are_the_ones_of_the_configured_revision(model: LocalEmbedder) -> None:
    from huggingface_hub import snapshot_download

    files = snapshot_download(
        EMBEDDING_MODEL_REPOSITORY,
        revision=EMBEDDING_MODEL_REVISION,
        allow_patterns=list(EMBEDDING_MODEL_FILES),
        local_files_only=True,
    )

    weights = (Path(files) / "model_optimized.onnx").read_bytes()
    assert hashlib.sha256(weights).hexdigest() == WEIGHTS_SHA256


def test_the_committed_vectors_are_the_ones_of_the_model(
    model: LocalEmbedder, tmp_path: Path
) -> None:
    committed = vector_store(DATA_DIR)
    made = VectorStore(tmp_path / "embeddings.jsonl")

    assert write_vectors(DATA_DIR, made, model) == (44, 0)

    differences = []
    for line in (tmp_path / "embeddings.jsonl").read_text(encoding="utf-8").splitlines():
        subject = json.loads(line)["subject"]
        now, before = made.of_subject(subject), committed.of_subject(subject)
        assert now is not None
        assert before is not None
        assert now.text_sha256 == before.text_sha256
        pairs = zip(now.vector, before.vector, strict=True)
        differences.append(max(abs(one - other) for one, other in pairs))
    assert len(differences) == 44
    assert max(differences) <= TOLERANCE


def test_the_model_finds_the_same_clauses_as_the_committed_vectors(model: LocalEmbedder) -> None:
    committed = policy_retrievers(DATA_DIR)
    embeddings = DenseRetriever(load_policy(DATA_DIR), model, model, PASSAGES_SENT)
    live = HybridRetriever((committed.bm25, embeddings), PASSAGES_SENT)

    questions = [question.text for question in load_questions(DATA_DIR)]

    assert len(questions) == 20
    for question in questions:
        assert live.retrieve(question) == committed.hybrid.retrieve(question)
