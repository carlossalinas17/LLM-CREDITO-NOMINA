"""The fixed text of the README agrees with the code, the ledger and what is really built.

No file says how many paid runs were published, so that statement is reviewed by a person.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

import pytest

from app.infrastructure.hybrid_retriever import RRF_CONSTANT
from app.infrastructure.jsonl_store import CallRecording
from app.infrastructure.replay_answer_writer import AnswerRecording
from app.infrastructure.spend_guard import LedgerCall, read_ledger
from app.settings import EMBEDDING_MODEL_ID, PASSAGES_SENT
from eval.corpus.build import DATA_DIR
from eval.wiring import ledger_path

# The ledger only grows, so each milestone is a slice of it. The second number is fixed at the end
# of Milestone 2: a later call, such as one of Milestone 3, is not a trial of the policy questions.
# A receipt recorded again before that end would count as a trial, and nothing here could tell.
MILESTONE_1_CALLS = 33
MILESTONE_2_END = 61

_START, _END = "<!-- results:start -->", "<!-- results:end -->"

# What was cut from Milestone 3, as the README writes it. "escane" is the start of "escaneos".
CUT_SERVICES = {
    "Textract": r"\btextract\b",
    "scans": r"\bescane",
    "S3": r"\bs3\b",
    "DynamoDB": r"\bdynamodb\b",
}


@pytest.fixture(scope="module")
def generated() -> str:
    return _readme().split(_START)[1].split(_END)[0]


@pytest.fixture(scope="module")
def fixed() -> str:
    """Everything that `eval run` does not write."""
    before, rest = _readme().split(_START)
    return before + rest.split(_END)[1]


@pytest.fixture(scope="module")
def calls() -> list[LedgerCall]:
    return read_ledger(ledger_path(DATA_DIR))


@pytest.fixture(scope="module")
def published() -> list[AnswerRecording]:
    text = (DATA_DIR / "recordings" / "policy-answers.jsonl").read_text(encoding="utf-8")
    return [AnswerRecording.model_validate_json(line) for line in text.split("\n") if line]


def _readme() -> str:
    return (DATA_DIR.parents[1] / "README.md").read_text(encoding="utf-8")


def the_only(pattern: str, text: str) -> str:
    """Return the group of a phrase that must be in the text exactly once."""
    found = re.findall(pattern, text)
    assert len(found) == 1, pattern
    return str(found[0])


def milestone_2(calls: Sequence[LedgerCall]) -> Sequence[LedgerCall]:
    return calls[MILESTONE_1_CALLS:MILESTONE_2_END]


def trial_calls(calls: Sequence[LedgerCall], published: Sequence[CallRecording]) -> int:
    """Every call of the milestone without a published answer, whether it was settled or not."""
    return len(milestone_2(calls)) - len(published)


def without_a_call(
    recordings: Iterable[CallRecording], calls: Sequence[LedgerCall]
) -> list[CallRecording]:
    """Return the recordings that no settled call of the milestone paid for, one to one."""
    paid = Counter(
        (call.model_id, call.input_tokens, call.output_tokens)
        for call in milestone_2(calls)
        if call.settled
    )
    missing = []
    for recording in recordings:
        key = (recording.model_id, recording.input_tokens, recording.output_tokens)
        if paid[key]:
            paid[key] -= 1
        else:
            missing.append(recording)
    return missing


def later_call(calls: Sequence[LedgerCall]) -> LedgerCall:
    return calls[-1].model_copy(update={"at": datetime(2027, 1, 2, tzinfo=UTC), "input_tokens": 9})


def test_the_calls_of_milestone_1_are_the_first_33(calls: list[LedgerCall]) -> None:
    last = calls[MILESTONE_1_CALLS - 1]

    assert last.at.isoformat() == "2026-12-30T00:13:29.835260+00:00"
    assert len(calls) >= MILESTONE_2_END
    assert all(call.at > last.at for call in calls[MILESTONE_1_CALLS:])


def test_the_readme_says_how_many_trial_calls_were_made(
    fixed: str, calls: list[LedgerCall], published: list[AnswerRecording]
) -> None:
    stated = int(the_only(r"\*\*(\d+) llamadas de prueba\*\*", fixed))

    assert stated == trial_calls(calls, published)


def test_later_calls_do_not_change_the_number_of_trials(
    calls: list[LedgerCall], published: list[AnswerRecording]
) -> None:
    later = [*calls, later_call(calls), later_call(calls)]

    assert trial_calls(later, published) == trial_calls(calls, published) > 0


def test_every_published_answer_was_paid_in_milestone_2(
    calls: list[LedgerCall], published: list[AnswerRecording]
) -> None:
    assert len(published) == 20
    assert without_a_call(published, calls) == []


def test_an_answer_recorded_again_needs_a_new_end_of_the_milestone(
    calls: list[LedgerCall], published: list[AnswerRecording]
) -> None:
    """Its new call is after the end, so the count of trials would no longer be right."""
    again = published[0].model_copy(update={"input_tokens": 9, "output_tokens": 85})
    later = [*calls, later_call(calls)]
    assert (later[-1].input_tokens, later[-1].output_tokens) == (9, 85)

    assert without_a_call([again, *published[1:]], later) == [again]


def test_the_first_measurement_is_the_one_of_the_table(fixed: str, generated: str) -> None:
    stated = the_only(r"BM25 solo se midió primero y encontró \*\*(\d+ de \d+)\*\*", fixed)

    assert stated == the_only(r"\| Solo BM25 \| (\d+ de \d+) \|", generated) == "10 de 14"


def test_the_readme_says_that_nothing_was_tuned_after_either_measurement(fixed: str) -> None:
    """The sentences are pinned, not their truth: no test can see what was tried before a commit."""
    the_only(r"(El método cambió por un resultado)", fixed)
    the_only(r"(No se ajustó nada después de ninguna de las dos mediciones)", fixed)


def test_the_stated_fusion_is_the_one_of_the_code(fixed: str) -> None:
    constant = the_only(r"constante de (\d+)", fixed)
    depth = the_only(r"peso igual y solo las (\d+) primeras posiciones de cada lista", fixed)

    assert (int(constant), int(depth)) == (RRF_CONSTANT, PASSAGES_SENT)


def test_the_embedding_model_is_named_beside_the_table_and_in_it(
    fixed: str, generated: str
) -> None:
    assert the_only(r"modelo local `([^`]+)`", fixed) == EMBEDDING_MODEL_ID
    assert the_only(r"Modelo de embeddings: `([^`]+)`", generated) == EMBEDDING_MODEL_ID


@pytest.mark.parametrize("name", ["faiss", "vector database", "base de datos vectorial"])
def test_no_index_service_is_claimed(name: str) -> None:
    assert name not in _readme().lower()


def next_steps(readme: str) -> tuple[str, str]:
    """Split the README into the next steps of the project and everything else."""
    before, section = readme.split("## Siguientes pasos\n")
    planned, excluded = section.split("Fuera del alcance de la demostración:")
    return planned, before + excluded


def claims_that_it_is_built(text: str) -> list[str]:
    """List the sentences that name a cut service without denying it.

    A "no" anywhere in the sentence is taken as a denial, so each one is still read by a person.
    """
    sentences = re.split(r"(?<=[.:;])\s+|\n", text)
    return [
        sentence
        for sentence in sentences
        if any(re.search(service, sentence, re.IGNORECASE) for service in CUT_SERVICES.values())
        and not re.search(r"\bno\b", sentence, re.IGNORECASE)
    ]


@pytest.mark.parametrize("service", CUT_SERVICES)
def test_a_service_that_was_cut_is_a_next_step(service: str) -> None:
    planned, _ = next_steps(_readme())

    assert re.search(CUT_SERVICES[service], planned, re.IGNORECASE)


def test_no_other_part_says_that_a_service_that_was_cut_is_built() -> None:
    _, rest = next_steps(_readme())

    assert claims_that_it_is_built(rest) == []


@pytest.mark.parametrize(
    "claim",
    [
        "Los escaneos se leen con OCR.",
        "- **Lectura**: Amazon Textract obtiene el texto.",
        "Los archivos se guardan en S3; no hacen falta credenciales.",
        "| Registro | DynamoDB |",
    ],
)
def test_the_checker_finds_a_claim_and_accepts_its_denial(claim: str) -> None:
    assert len(claims_that_it_is_built(f"No se midió el OCR. {claim}\nOtro párrafo.")) == 1
    assert claims_that_it_is_built("El corpus no contiene escaneos y no se usa S3.") == []


def test_the_ledger_is_in_the_order_of_the_calls() -> None:
    """The slices above are positions, so the order of the file has to be the order of the calls."""
    calls = json.loads(ledger_path(DATA_DIR).read_bytes())["calls"]
    times = [datetime.fromisoformat(call["at"]) for call in calls]

    assert times == sorted(times)
