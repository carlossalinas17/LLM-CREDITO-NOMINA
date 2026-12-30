"""What each retriever finds for the frozen questions in the committed policy.

These are measured values, not goals. A change here changes what is sent to the model, so it
needs new recordings, and the README has to say what was adjusted after measuring. The vectors
are the committed ones: the embedding model is not run, and nothing opens a connection.
"""

import json
import socket

import pytest

from app.infrastructure.hybrid_retriever import RRF_CONSTANT
from app.settings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_ID, PASSAGES_SENT
from eval.corpus.build import DATA_DIR
from eval.metrics import Share
from eval.policy_metrics import clause_retrieved
from eval.policy_questions import load_questions
from eval.policy_vectors import require_current_vectors
from eval.wiring import PolicyRetrievers, policy_retriever, policy_retrievers, vector_store

# The clauses found by BM25 alone for each question, best first. The search is lexical, so four
# paraphrased questions miss their clause: Q10, Q12 and Q14 share no word with it, and in Q08 it
# is the ninth.
RETRIEVED = {
    "Q01": [8, 14, 10, 18, 9],
    "Q02": [4, 3, 16, 15],
    "Q03": [15, 16, 20, 19, 13],
    "Q04": [16, 15, 17, 19, 3],
    "Q05": [17],
    "Q06": [11, 12, 8, 14, 3],
    "Q07": [19, 5, 2, 7, 16],
    "Q08": [20, 4, 18, 3, 16],
    "Q09": [18, 12, 20, 8, 14],
    "Q10": [20, 3, 12, 4, 11],
    "Q11": [13, 3, 20, 10, 18],
    "Q12": [],
    "Q13": [13, 15, 6, 19, 18],
    "Q14": [4, 3, 12, 11, 8],
    "Q15": [19, 4, 16, 3, 2],
    "Q16": [3, 4, 20],
    "Q17": [16, 3, 2, 15, 18],
    "Q18": [17, 4, 3, 20],
    "Q19": [],
    "Q20": [14, 8, 15, 18, 9],
}

# The clauses found by the hybrid, which are the ones sent to the model. They were measured once,
# with the fusion fixed before, and nothing was adjusted. It misses Q13, whose clause is third for
# BM25 but ninth for the embeddings, and Q14, whose clause is in neither first five.
HYBRID = {
    "Q01": [8, 14, 18, 9, 10],
    "Q02": [4, 16, 15, 3, 5],
    "Q03": [15, 16, 14, 20, 18],
    "Q04": [16, 15, 3, 9, 17],
    "Q05": [17, 9, 16, 14, 15],
    "Q06": [11, 12, 8, 3, 18],
    "Q07": [19, 5, 16, 2, 7],
    "Q08": [4, 16, 9, 20, 19],
    "Q09": [18, 20, 12, 8, 14],
    "Q10": [15, 20, 3, 14, 12],
    "Q11": [13, 14, 3, 15, 20],
    "Q12": [3, 2, 14, 18, 8],
    "Q13": [18, 3, 13, 11, 15],
    "Q14": [3, 11, 8, 4, 12],
    "Q15": [16, 3, 19, 4, 18],
    "Q16": [3, 4, 16, 5, 20],
    "Q17": [3, 16, 2, 18, 15],
    "Q18": [4, 3, 20, 17, 9],
    "Q19": [11, 10, 17, 19, 3],
    "Q20": [14, 8, 15, 18, 9],
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="module")
def retrievers() -> PolicyRetrievers:
    return policy_retrievers(DATA_DIR)


def test_the_committed_vectors_are_the_ones_of_the_committed_texts() -> None:
    """Checked without the model: a changed clause or question needs `python -m eval embed`."""
    require_current_vectors(DATA_DIR, vector_store(DATA_DIR))

    text = (DATA_DIR / "policy" / "embeddings.jsonl").read_text(encoding="utf-8")
    lines = [json.loads(line) for line in text.splitlines()]
    assert len(lines) == 44  # 20 clauses, 20 frozen questions and 4 trial ones
    assert {line["model_id"] for line in lines} == {EMBEDDING_MODEL_ID}
    assert {len(line["vector"]) for line in lines} == {EMBEDDING_DIMENSIONS}


def test_bm25_alone_finds_the_same_clauses_on_every_platform(retrievers: PolicyRetrievers) -> None:
    retrieved = {
        question.id: [passage.number for passage in retrievers.bm25.retrieve(question.text)]
        for question in load_questions(DATA_DIR)
    }

    assert retrieved == RETRIEVED


def test_the_clauses_that_are_sent_are_the_same_on_every_platform() -> None:
    retriever = policy_retriever(DATA_DIR)

    retrieved = {
        question.id: [passage.number for passage in retriever.retrieve(question.text)]
        for question in load_questions(DATA_DIR)
    }

    assert (RRF_CONSTANT, PASSAGES_SENT) == (60, 5)
    assert retrieved == HYBRID


def test_the_clause_that_answers_is_retrieved_as_often_as_measured(
    retrievers: PolicyRetrievers,
) -> None:
    questions = load_questions(DATA_DIR)
    counts = {
        name: clause_retrieved([(question, found(question.text)) for question in questions])
        for name, found in {
            "bm25": retrievers.bm25.retrieve,
            "embeddings": retrievers.embeddings.retrieve,
            "hybrid": retrievers.hybrid.retrieve,
        }.items()
    }

    assert counts == {
        "bm25": Share(10, 14),
        "embeddings": Share(12, 14),
        "hybrid": Share(12, 14),
    }
