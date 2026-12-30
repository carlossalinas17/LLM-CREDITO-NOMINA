"""The questions about the credit policy and what is expected of each one.

The frozen set is what gets published. The trial questions are only for adjusting the prompt.
Both are checked against the policy when they are loaded, so before any call.
"""

from collections import Counter
from collections.abc import Iterator, Sequence
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, TypeAdapter

from app.core.evidence import NUMBER, prints
from app.core.policy_document import Passage, parse_policy
from app.core.words import folded_words
from eval.policy_facts import states

# The clause with the worked example. Its amounts can be quoted, so no calculation asks for them.
EXAMPLE_HEADING = "Ejemplo de cálculo"


class QuestionKind(StrEnum):
    CLOSE_WORDING = "close_wording"
    PARAPHRASED = "paraphrased"
    RELATED_TOPIC = "related_topic"  # about loans, but the policy does not say it
    UNRELATED_TOPIC = "unrelated_topic"
    CALCULATION = "calculation"

    @property
    def is_answerable(self) -> bool:
        return self in (QuestionKind.CLOSE_WORDING, QuestionKind.PARAPHRASED)


QUESTIONS_PER_KIND = {
    QuestionKind.CLOSE_WORDING: 7,
    QuestionKind.PARAPHRASED: 7,
    QuestionKind.RELATED_TOPIC: 4,
    QuestionKind.UNRELATED_TOPIC: 1,
    QuestionKind.CALCULATION: 1,
}


class TrialQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    text: str


class PolicyQuestion(TrialQuestion):
    """A frozen question. Each fact is a list of variants, and any of them states it."""

    kind: QuestionKind
    accepted_clauses: tuple[int, ...] = ()
    facts: tuple[tuple[str, ...], ...] = ()


# An error names the field, never the text of a question. The setting of the adapter is the one
# that counts: Pydantic ignores the one of the model here.
_HIDDEN_INPUT = ConfigDict(hide_input_in_errors=True)
_QUESTIONS = TypeAdapter(tuple[PolicyQuestion, ...], config=_HIDDEN_INPUT)
_TRIAL_QUESTIONS = TypeAdapter(tuple[TrialQuestion, ...], config=_HIDDEN_INPUT)


class QuestionProblem(StrEnum):
    REPEATED_ID = "repeated_id"
    NO_EXPECTED_ANSWER = "no_expected_answer"
    UNEXPECTED_ANSWER = "unexpected_answer"
    UNKNOWN_CLAUSE = "unknown_clause"
    FACT_NOT_IN_CLAUSE = "fact_not_in_clause"
    AMOUNT_OF_THE_EXAMPLE = "amount_of_the_example"
    IN_THE_FROZEN_SET = "in_the_frozen_set"


class QuestionFailed(Exception):
    """A problem reduced to what may be shown: its code or type, and the question id."""

    def __init__(self, question_id: str, problem: str) -> None:
        super().__init__(f"{problem} in question {question_id}")


class QuestionCountsWrong(Exception):
    """The set does not have the agreed number of questions of each kind."""


class ClauseNotFound(Exception):
    """No clause, or more than one, has the heading."""


def load_policy(data_dir: Path) -> tuple[Passage, ...]:
    path = data_dir / "policy" / "politica-credito.md"
    return parse_policy(path.read_text(encoding="utf-8"))


def load_questions(data_dir: Path) -> tuple[PolicyQuestion, ...]:
    questions = _QUESTIONS.validate_json((data_dir / "policy" / "questions.json").read_bytes())
    validate_questions(questions, load_policy(data_dir))
    return questions


def load_trial_questions(data_dir: Path) -> tuple[TrialQuestion, ...]:
    """The frozen set is loaded too: a trial question must not be one of its questions."""
    content = (data_dir / "policy" / "trial-questions.json").read_bytes()
    trials = _TRIAL_QUESTIONS.validate_json(content)
    validate_trial_questions(trials, load_questions(data_dir))
    return trials


def clause_headed(policy: Sequence[Passage], heading: str) -> Passage:
    found = [passage for passage in policy if passage.heading == heading]
    if len(found) != 1:
        raise ClauseNotFound(f"{len(found)} clauses are headed {heading}")
    return found[0]


def validate_questions(questions: Sequence[PolicyQuestion], policy: Sequence[Passage]) -> None:
    """Raise on the first problem: a wrong expectation would be published as a wrong answer."""
    _require_unique_ids(questions)
    example = clause_headed(policy, EXAMPLE_HEADING)
    for question in questions:
        problem = next(_problems(question, policy, example), None)
        if problem is not None:
            raise QuestionFailed(question.id, problem)
    if Counter(question.kind for question in questions) != QUESTIONS_PER_KIND:
        raise QuestionCountsWrong


def validate_trial_questions(
    trials: Sequence[TrialQuestion], frozen: Sequence[PolicyQuestion]
) -> None:
    """Case, accents and punctuation do not make a frozen question a different one."""
    _require_unique_ids(trials)
    published = [folded_words(question.text) for question in frozen]
    for trial in trials:
        if folded_words(trial.text) in published:
            raise QuestionFailed(trial.id, QuestionProblem.IN_THE_FROZEN_SET)


def _require_unique_ids(questions: Sequence[TrialQuestion]) -> None:
    for question_id, count in Counter(question.id for question in questions).items():
        if count > 1:
            raise QuestionFailed(question_id, QuestionProblem.REPEATED_ID)


def _problems(
    question: PolicyQuestion, policy: Sequence[Passage], example: Passage
) -> Iterator[QuestionProblem]:
    if not question.kind.is_answerable:
        if question.accepted_clauses or question.facts:
            yield QuestionProblem.UNEXPECTED_ANSWER
        if question.kind is QuestionKind.CALCULATION and any(
            prints(example.text, number) for number in NUMBER.findall(question.text)
        ):
            yield QuestionProblem.AMOUNT_OF_THE_EXAMPLE
        return
    if not question.accepted_clauses or not question.facts:
        yield QuestionProblem.NO_EXPECTED_ANSWER
    accepted = {
        passage.number: passage.text
        for passage in policy
        if passage.number in question.accepted_clauses
    }
    if accepted.keys() != set(question.accepted_clauses):
        yield QuestionProblem.UNKNOWN_CLAUSE
    for variants in question.facts:
        if not any(states(text, variants) for text in accepted.values()):
            yield QuestionProblem.FACT_NOT_IN_CLAUSE
