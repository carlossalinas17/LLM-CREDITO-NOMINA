"""What the viewer gets for a policy question: one of three outcomes, never two of them.

The policy, the retrieval and the checks are the real ones. The results are compared as the JSON
that is sent.
"""

import hashlib
import shutil
from pathlib import Path
from typing import Any

import pytest

from app.api.presenters import present_answer
from app.composition import answer_store, policy_retriever, replay_answer_writer
from app.core.answer_question import AnswerPolicyQuestion
from app.core.policy_answer import DraftCitation
from app.settings import DATA_DIR, Origin, Provider
from tests.answers import record_answer
from tests.fakes import FakeAnswerWriter, FakePassageRetriever

CAP = "¿Cuál es el tope de descuento?"
SAVINGS = "¿Una caja de ahorro que se descuenta en cada pago se toma como una deuda?"
AUSTRALIA = "¿Cuál es la capital de Australia?"
RECORDED = {"code": "recorded", "label": "Respuesta grabada"}


def result_of(
    question: str, data_dir: Path = DATA_DIR, answered_by: Origin = Origin.RECORDED
) -> dict[str, Any]:
    writer = replay_answer_writer(answer_store(data_dir), Provider.ANTHROPIC)
    answer = AnswerPolicyQuestion(policy_retriever(data_dir), writer).execute(question)
    return present_answer(answer, answered_by).model_dump(mode="json")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A copy whose recordings a test may replace."""
    return shutil.copytree(DATA_DIR, tmp_path / "data", ignore=shutil.ignore_patterns("corpus"))


def test_an_answer_has_the_clause_that_it_cites_and_the_quote() -> None:
    result = result_of(CAP)

    (citation,) = result.pop("citations")
    assert (citation["clause_number"], "40%" in citation["quote"]) == (8, True)
    assert citation["clause_heading"].strip()
    assert citation["quote"] in citation["clause_text"]
    assert len(citation["clause_text"]) > len(citation["quote"])  # the clause, not the quote again
    assert "40%" in result.pop("answer")
    model = result.pop("model")
    assert model["model_id"] == "claude-haiku-5-5"
    assert set(model) == {
        "model_id",
        "prompt_version",
        "input_tokens",
        "output_tokens",
        "latency_ms",
    }
    assert result == {
        "origin": RECORDED,
        "question_id": hashlib.sha256(CAP.encode()).hexdigest(),
        "outcome": "answered",
        "message": None,
    }


def test_every_citation_of_an_answer_is_returned_with_its_own_clause() -> None:
    citations = result_of(SAVINGS)["citations"]

    assert len(citations) == 2
    assert all(citation["quote"] in citation["clause_text"] for citation in citations)


def test_what_the_policy_does_not_say_has_its_own_message() -> None:
    result = result_of(AUSTRALIA)

    assert result["outcome"] == "not_in_policy"
    assert result["message"] == "No se encontró la respuesta en la política."
    assert (result["answer"], result["citations"], result["origin"]) == (None, [], RECORDED)
    assert result["model"]["model_id"] == "claude-haiku-5-5"  # it was asked, and it found nothing


def test_a_withheld_answer_does_not_show_what_was_rejected(data: Path) -> None:
    quote = "el tope de descuento es del 95% del neto"
    record_answer(data, CAP, "El tope es del 95%.", DraftCitation("8", quote))

    result = result_of(CAP, data)

    assert result["outcome"] == "withheld"
    assert result["message"] == (
        "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento."
    )
    assert (result["answer"], result["citations"]) == (None, [])
    assert "95" not in str({**result, "question_id": "", "model": None})


@pytest.mark.parametrize(
    ("answered_by", "label"),
    [(Origin.RECORDED, "Respuesta grabada"), (Origin.LIVE, "Respuesta en vivo")],
)
def test_the_origin_is_the_one_of_the_reply(answered_by: Origin, label: str) -> None:
    origin = result_of(CAP, answered_by=answered_by)["origin"]

    assert origin == {"code": answered_by.value, "label": label}


def test_a_question_without_passages_says_that_the_model_was_not_called() -> None:
    use_case = AnswerPolicyQuestion(FakePassageRetriever(), FakeAnswerWriter(None))

    result = present_answer(use_case.execute(CAP), Origin.LIVE).model_dump(mode="json")

    assert result["origin"] == {"code": "not_called", "label": "No se consultó al modelo"}
    assert (result["outcome"], result["model"]) == ("not_in_policy", None)
