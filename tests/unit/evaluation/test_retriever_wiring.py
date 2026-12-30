"""Which retriever feeds the answers, and where the vector of a question comes from.

The vectors are written by hand, so that the embeddings ranking is clauses 1, 2, 3 and so on for
every question. Nothing here says how well the real model retrieves.
"""

import math
import shutil
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from app.core.answer_question import AnswerPolicyQuestion
from app.core.policy_answer import AnswerDraft
from app.core.policy_document import Passage
from app.infrastructure.dense_retriever import embedded_text
from app.infrastructure.embedding_vectors import EmbeddedText, VectorMissing, text_sha256
from app.infrastructure.local_embedder import EmbeddingModel, EmbeddingModelUnavailable
from app.settings import EMBEDDING_MODEL_ID
from eval.corpus.build import DATA_DIR
from eval.policy_questions import load_policy
from eval.wiring import answering_retriever, policy_retriever, policy_retrievers, vector_store
from tests.fakes import FakeAnswerWriter, StubEmbeddingModel
from tests.receipts import CLEAN_EXTRACTION

RATE = "¿Cuál es la tasa de interés anual?"  # BM25 finds clause 17 and no other
CAPITAL = "¿Cuál es la capital de Australia?"  # BM25 finds nothing
NEW = "¿Y la tasa de interés?"  # it has no committed vector
FIRST_CLAUSE = (1.0, 0.0)


class NearFirstClause(StubEmbeddingModel):
    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        self.texts.extend(documents)
        return iter([FIRST_CLAUSE for _ in documents])


@pytest.fixture
def data(tmp_path: Path) -> Path:
    ignored = shutil.ignore_patterns("embeddings.jsonl")
    shutil.copytree(DATA_DIR / "policy", tmp_path / "policy", ignore=ignored)
    vectors: dict[str, Sequence[float]] = {RATE: FIRST_CLAUSE, CAPITAL: FIRST_CLAUSE}
    for clause in load_policy(tmp_path):
        angle = math.radians(clause.number)
        vectors[embedded_text(clause)] = (math.cos(angle), math.sin(angle))
    vector_store(tmp_path).replace_all(
        EmbeddedText(
            model_id=EMBEDDING_MODEL_ID,
            subject=f"text:{position}",
            text_sha256=text_sha256(text),
            vector=tuple(vector),
        )
        for position, (text, vector) in enumerate(vectors.items())
    )
    return tmp_path


def numbers(passages: Sequence[Passage]) -> list[int]:
    return [passage.number for passage in passages]


def test_the_three_retrievers_share_the_policy_and_the_committed_vectors(data: Path) -> None:
    retrievers = policy_retrievers(data)

    assert numbers(retrievers.bm25.retrieve(RATE)) == [17]
    assert numbers(retrievers.embeddings.retrieve(RATE)) == [1, 2, 3, 4, 5]
    assert numbers(retrievers.hybrid.retrieve(RATE)) == [1, 17, 2, 3, 4]
    assert numbers(retrievers.bm25.retrieve(CAPITAL)) == []
    assert numbers(retrievers.hybrid.retrieve(CAPITAL)) == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("retriever_of", [policy_retriever, answering_retriever])
def test_only_the_passages_of_the_hybrid_are_sent(data: Path, retriever_of: object) -> None:
    assert callable(retriever_of)
    writer = FakeAnswerWriter(AnswerDraft(None, (), CLEAN_EXTRACTION.meta))

    AnswerPolicyQuestion(retriever_of(data), writer).execute(RATE)

    ((_, sent),) = writer.requests
    assert numbers(sent) == [1, 2, 3, 4, 17]


def test_a_new_question_goes_to_the_local_model_without_a_download(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    downloads: list[bool] = []
    model = NearFirstClause()

    def load(download: bool = False) -> EmbeddingModel:
        downloads.append(download)
        return model

    monkeypatch.setattr("app.composition.embedding_model", load)
    before = (data / "policy" / "embeddings.jsonl").read_bytes()
    retriever = answering_retriever(data)

    retriever.retrieve(RATE)
    assert downloads == []  # a committed question does not need the model

    assert numbers(retriever.retrieve(NEW)) == [1, 17, 2, 3, 4]
    assert model.texts == [NEW]
    assert downloads == [False]
    assert (data / "policy" / "embeddings.jsonl").read_bytes() == before


def test_a_new_question_without_the_model_is_an_error_and_not_the_result_of_bm25(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def load(download: bool = False) -> EmbeddingModel:
        raise ImportError("No module named 'fastembed'")

    monkeypatch.setattr("app.composition.embedding_model", load)

    with pytest.raises(EmbeddingModelUnavailable):
        answering_retriever(data).retrieve(NEW)


def test_the_evaluation_never_asks_the_local_model(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def load(download: bool = False) -> EmbeddingModel:
        pytest.fail("the local model was loaded")

    monkeypatch.setattr("app.composition.embedding_model", load)

    with pytest.raises(VectorMissing):
        policy_retriever(data).retrieve(NEW)
