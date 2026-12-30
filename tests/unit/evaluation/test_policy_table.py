"""The policy section of the README: what it says, and what cost and latency cover."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from app.core.policy_document import Passage
from app.settings import MODEL_PRICES, Provider
from eval.corpus.build import DATA_DIR
from eval.metrics import Cost, Latency, Share
from eval.policy_metrics import PolicyMetrics, RetrieverHits, compute_policy_metrics
from eval.policy_questions import load_questions
from eval.policy_runner import evaluate_questions
from eval.policy_table import PolicyLabels, render_policy_section
from eval.wiring import answer_store, policy_retriever, replay_answer_writer

LABELS = PolicyLabels(
    questions=18,
    clauses=21,
    model_id="some-model",
    prompt_version="policy-answer-v9",
    first_recorded=date(2026, 12, 30),
    last_recorded=date(2026, 12, 30),
    embedding_model_id="some-repository/some-embeddings@1",
    passages_sent=4,
)
# Every count is different, so no row can show the value of another one.
METRICS = PolicyMetrics(
    hits=RetrieverHits(bm25=Share(8, 14), embeddings=Share(9, 14), hybrid=Share(10, 14)),
    correct=Share(12, 14),
    not_answered=Share(1, 14),
    correctly_not_answered=Share(3, 4),
    wrong_and_shown=Share(2, 18),
    valid_citations=Share(15, 16),
    cost=Cost(Decimal("0.0045"), calls=17),
    latency=Latency(p50_ms=950, p95_ms=3528),
)
SECTION = render_policy_section(LABELS, METRICS)


class NothingFor:
    """Another retriever, except for one question, for which it finds nothing."""

    def __init__(self, question: str) -> None:
        self._question = question
        self._retriever = policy_retriever(DATA_DIR)

    def retrieve(self, question: str) -> Sequence[Passage]:
        return () if question == self._question else self._retriever.retrieve(question)


def value_of(label: str, section: str = SECTION) -> str:
    """Return the value of the only row that starts with the label."""
    (row,) = [line for line in section.splitlines() if line.startswith(f"| {label}")]
    return row.split("|")[2].strip()


def test_the_section_has_its_own_heading() -> None:
    assert SECTION.startswith("### Preguntas sobre la política de crédito\n\n")


@pytest.mark.parametrize(
    ("label", "value"),
    [
        ("Solo BM25", "8 de 14"),
        ("Solo embeddings", "9 de 14"),
        ("Híbrida", "10 de 14"),
        ("Respuestas correctas", "12 de 14"),
        ("Preguntas con respuesta en la política que no se respondieron", "1 de 14"),
        ("Preguntas sin respuesta en la política", "3 de 4"),
        ("**Respuestas incorrectas mostradas**", "2 de 18"),
        ("Citas válidas antes de la comprobación", "15 de 16"),
    ],
)
def test_every_metric_is_a_count_with_its_total(label: str, value: str) -> None:
    assert value_of(label) == value


def test_no_metric_is_shown_as_a_percentage() -> None:
    assert "%" not in SECTION


def test_the_depth_of_the_search_is_the_number_of_passages_sent() -> None:
    assert "entre las 4 primeras (hit@4)" in SECTION


def test_the_cost_has_its_mean_its_total_and_its_calls() -> None:
    assert value_of("Costo por pregunta, según los tokens grabados") == (
        "USD 0.000265 en promedio; USD 0.0045 en total (17 llamadas)"
    )


def test_the_latency_is_labelled_as_model_call_time() -> None:
    assert value_of("Tiempo de la llamada al modelo por pregunta") == "p50 950 ms; p95 3,528 ms"


def test_the_header_line_says_what_was_measured_and_how() -> None:
    header = SECTION.splitlines()[2]

    for part in (
        "18 preguntas",
        "21 cláusulas",
        "Modelo: `some-model`",
        "Prompt: `policy-answer-v9`",
        "Fecha de grabación: 2026-12-30 (UTC)",
        "Llamadas al modelo: 17",
        "Recuperación híbrida (BM25 y embeddings locales)",
        "4 cláusulas por pregunta",
        "Modelo de embeddings: `some-repository/some-embeddings@1`",
    ):
        assert part in header


def test_recordings_of_several_days_show_the_first_and_the_last() -> None:
    section = render_policy_section(replace(LABELS, last_recorded=date(2027, 1, 2)), METRICS)

    assert "Fecha de grabación: 2026-12-30 a 2027-01-02 (UTC)" in section


@pytest.mark.parametrize("name", ["vectorial", "vector database", "faiss"])
def test_no_index_service_is_named(name: str) -> None:
    assert name not in SECTION.lower()


@pytest.mark.parametrize(("without_passages", "calls"), [(None, 20), ("Q19", 19)])
def test_cost_and_latency_state_the_recorded_calls(
    without_passages: str | None, calls: int
) -> None:
    questions = load_questions(DATA_DIR)
    skipped = next((one.text for one in questions if one.id == without_passages), "")
    writer = replay_answer_writer(answer_store(DATA_DIR), Provider.ANTHROPIC)

    answers = evaluate_questions(questions, NothingFor(skipped), writer)
    section = render_policy_section(
        LABELS, compute_policy_metrics(answers, METRICS.hits, MODEL_PRICES)
    )

    assert f"Llamadas al modelo: {calls}." in section
    assert value_of("Costo por pregunta", section).endswith(f"en total ({calls} llamadas)")
    paid = [one.answer.meta for one in answers if one.answer.meta is not None]
    assert len(paid) == calls and all(call.latency_ms > 0 for call in paid)
