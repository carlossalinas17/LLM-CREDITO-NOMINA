"""What the retriever finds for the frozen questions in the committed policy. No model is called.

These are measured values, not goals. A change here changes what is sent to the model, so it
needs new recordings, and the README has to say what was adjusted after measuring.
"""

from app.settings import PASSAGES_SENT
from eval.corpus.build import DATA_DIR
from eval.metrics import Share
from eval.policy_metrics import clause_retrieved
from eval.policy_questions import load_questions
from eval.policy_vectors import require_current_vectors
from eval.wiring import policy_retriever, vector_store

# The clauses found for each question, best first. The search is lexical, so four paraphrased
# questions miss their clause: Q10, Q12 and Q14 share no word with it, and in Q08 it is the ninth.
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


def test_the_committed_vectors_are_the_ones_of_the_committed_texts() -> None:
    """Checked without the model: a changed clause or question needs `python -m eval embed`."""
    require_current_vectors(DATA_DIR, vector_store(DATA_DIR))


def test_each_question_retrieves_the_same_clauses_on_every_platform() -> None:
    retriever = policy_retriever(DATA_DIR)

    retrieved = {
        question.id: [passage.number for passage in retriever.retrieve(question.text)]
        for question in load_questions(DATA_DIR)
    }

    assert retrieved == RETRIEVED


def test_the_clause_that_answers_is_retrieved_as_often_as_measured() -> None:
    retriever = policy_retriever(DATA_DIR)

    retrieved = [
        (question, retriever.retrieve(question.text)) for question in load_questions(DATA_DIR)
    ]

    assert PASSAGES_SENT == 5
    assert clause_retrieved(retrieved) == Share(10, 14)
