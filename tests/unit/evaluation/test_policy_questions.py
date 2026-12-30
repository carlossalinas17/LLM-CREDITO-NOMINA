"""The question set: its shape, and expected answers that the policy really holds."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.policy_document import Passage
from eval.policy_questions import (
    EXAMPLE_HEADING,
    ClauseNotFound,
    PolicyQuestion,
    QuestionCountsWrong,
    QuestionFailed,
    QuestionKind,
    TrialQuestion,
    clause_headed,
    load_questions,
    load_trial_questions,
    validate_questions,
    validate_trial_questions,
)

POLICY = (
    Passage(1, "Tope", "El tope es de 40% por periodo."),
    Passage(2, "Plazo", "El plazo es de 36 quincenas."),
    Passage(3, EXAMPLE_HEADING, "Neto de 10,000.00 y préstamos de 2,000.00: quedan 2,800.00."),
)

COUNTS = {
    QuestionKind.CLOSE_WORDING: 7,
    QuestionKind.PARAPHRASED: 7,
    QuestionKind.RELATED_TOPIC: 4,
    QuestionKind.UNRELATED_TOPIC: 1,
    QuestionKind.CALCULATION: 1,
}


def question(number: int, kind: QuestionKind, **changes: Any) -> PolicyQuestion:
    values: dict[str, Any] = {"id": f"Q{number:02}", "kind": kind, "text": f"Pregunta {number}"}
    if kind in (QuestionKind.CLOSE_WORDING, QuestionKind.PARAPHRASED):
        values |= {"accepted_clauses": (1,), "facts": (("40%",),)}
    return PolicyQuestion(**values | changes)


def question_set(**changes: Any) -> list[PolicyQuestion]:
    """A valid set of 20. `changes` apply to the first question of the kind they name."""
    kinds = [kind for kind, count in COUNTS.items() for _ in range(count)]
    first = {kind: kinds.index(kind) for kind in COUNTS}
    questions = [question(number, kind) for number, kind in enumerate(kinds, start=1)]
    for kind_name, values in changes.items():
        position = first[QuestionKind(kind_name)]
        questions[position] = question(position + 1, kinds[position], **values)
    return questions


def test_a_complete_set_is_valid() -> None:
    questions = question_set(
        paraphrased={"accepted_clauses": (1, 2), "facts": (("40%",), ("36 meses", "36 quincenas"))},
        calculation={"text": "¿Cuánto queda con un neto de 9,300.00 y préstamos de 1,100.00?"},
    )

    validate_questions(questions, POLICY)  # it raises on any problem


def test_a_repeated_id_is_refused_by_its_id() -> None:
    questions = [*question_set()[:-1], question(3, QuestionKind.CALCULATION)]

    with pytest.raises(QuestionFailed, match=r"repeated_id in question Q03$"):
        validate_questions(questions, POLICY)


@pytest.mark.parametrize("removed", [0, 7, 14, 18, 19])
def test_a_set_without_the_agreed_kinds_is_refused(removed: int) -> None:
    questions = question_set()
    del questions[removed]

    with pytest.raises(QuestionCountsWrong):
        validate_questions(questions, POLICY)


def test_twenty_questions_of_other_kinds_are_refused() -> None:
    questions = [*question_set()[:-1], question(20, QuestionKind.UNRELATED_TOPIC)]

    with pytest.raises(QuestionCountsWrong):
        validate_questions(questions, POLICY)


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"accepted_clauses": (1, 9)}, "unknown_clause"),
        ({"facts": (("50%",),)}, "fact_not_in_clause"),
        ({"facts": (("40%",), ("36 quincenas",))}, "fact_not_in_clause"),  # it is in clause 2
        ({"accepted_clauses": ()}, "no_expected_answer"),
        ({"facts": ()}, "no_expected_answer"),
    ],
)
@pytest.mark.parametrize("kind", ["close_wording", "paraphrased"])
def test_an_expected_answer_that_the_policy_lacks_is_refused(
    kind: str, changes: dict[str, Any], problem: str
) -> None:
    question_id = {"close_wording": "Q01", "paraphrased": "Q08"}[kind]

    with pytest.raises(QuestionFailed, match=rf"^{problem} in question {question_id}$"):
        validate_questions(question_set(**{kind: changes}), POLICY)


@pytest.mark.parametrize("changes", [{"accepted_clauses": (1,)}, {"facts": (("40%",),)}])
@pytest.mark.parametrize(
    ("kind", "question_id"),
    [("related_topic", "Q15"), ("unrelated_topic", "Q19"), ("calculation", "Q20")],
)
def test_a_question_without_an_answer_cannot_expect_one(
    kind: str, question_id: str, changes: dict[str, Any]
) -> None:
    with pytest.raises(QuestionFailed, match=rf"^unexpected_answer in question {question_id}$"):
        validate_questions(question_set(**{kind: changes}), POLICY)


@pytest.mark.parametrize("amount", ["10,000.00", "2,000.00", "2,800.00"])
def test_a_calculation_cannot_reuse_an_amount_of_the_example(amount: str) -> None:
    questions = question_set(calculation={"text": f"¿Cuánto queda con {amount} y 1,100.00?"})

    with pytest.raises(QuestionFailed, match=r"^amount_of_the_example in question Q20$"):
        validate_questions(questions, POLICY)


@pytest.mark.parametrize("policy", [POLICY[:2], (*POLICY, Passage(4, EXAMPLE_HEADING, "Otro."))])
def test_a_clause_is_found_only_when_its_heading_is_there_once(policy: tuple[Passage, ...]) -> None:
    with pytest.raises(ClauseNotFound, match=EXAMPLE_HEADING):
        clause_headed(policy, EXAMPLE_HEADING)
    with pytest.raises(ClauseNotFound):  # the reuse check cannot be skipped in silence
        validate_questions(question_set(), policy)


def test_a_clause_is_found_by_its_heading() -> None:
    assert clause_headed(POLICY, "Plazo") == POLICY[1]


def test_trial_questions_outside_the_frozen_set_are_valid() -> None:
    trials = [TrialQuestion(id="T1", text="Otra pregunta"), TrialQuestion(id="T2", text="Una más")]

    validate_trial_questions(trials, question_set())  # it raises on any problem


@pytest.mark.parametrize("text", ["Pregunta 5", "  ¿PREGUNTÁ   5? "])
def test_a_trial_question_of_the_frozen_set_is_refused_by_its_id(text: str) -> None:
    trials = [TrialQuestion(id="T1", text="Otra pregunta"), TrialQuestion(id="T2", text=text)]

    with pytest.raises(QuestionFailed, match=r"^in_the_frozen_set in question T2$"):
        validate_trial_questions(trials, question_set())


def test_a_repeated_trial_id_is_refused() -> None:
    trials = [TrialQuestion(id="T1", text="Una"), TrialQuestion(id="T1", text="Otra")]

    with pytest.raises(QuestionFailed, match=r"^repeated_id in question T1$"):
        validate_trial_questions(trials, question_set())


@pytest.fixture
def data(tmp_path: Path) -> Path:
    policy = "".join(f"### {p.number}. {p.heading}\n\n{p.text}\n\n" for p in POLICY)
    directory = tmp_path / "policy"
    directory.mkdir()
    (directory / "politica-credito.md").write_text(policy, encoding="utf-8")
    write_json(tmp_path, "questions.json", question_set())
    write_json(tmp_path, "trial-questions.json", [TrialQuestion(id="T1", text="¿Otra?")])
    return tmp_path


def write_json(data: Path, name: str, questions: list[Any]) -> None:
    content = [question.model_dump(mode="json") for question in questions]
    (data / "policy" / name).write_text(json.dumps(content), encoding="utf-8")


def test_the_files_are_loaded_in_their_order(data: Path) -> None:
    assert list(load_questions(data)) == question_set()
    assert load_trial_questions(data) == (TrialQuestion(id="T1", text="¿Otra?"),)


def test_the_files_are_validated_when_they_are_loaded(data: Path) -> None:
    write_json(data, "trial-questions.json", [TrialQuestion(id="T1", text="Pregunta 1")])
    with pytest.raises(QuestionFailed, match="T1"):
        load_trial_questions(data)

    write_json(data, "questions.json", question_set(calculation={"facts": (("40%",),)}))
    with pytest.raises(QuestionFailed, match="Q20"):
        load_questions(data)
    with pytest.raises(QuestionFailed, match="Q20"):  # both files, before any paid call
        load_trial_questions(data)


def test_a_malformed_file_is_refused_without_showing_its_text(data: Path) -> None:
    content = [{"id": "T1", "text": "ZUQX850230AB4", "note": "ZUQX850230AB4"}]
    (data / "policy" / "trial-questions.json").write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(ValidationError) as error:
        load_trial_questions(data)

    assert "ZUQX850230AB4" not in str(error.value)
