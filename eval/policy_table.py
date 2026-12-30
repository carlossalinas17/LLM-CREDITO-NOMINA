"""The policy section of the README, in Spanish. It goes after the tables of the receipts.

Every metric is a count with its total: with so few questions, a percentage alone would mislead.
"""

from dataclasses import dataclass
from datetime import date

from eval.metrics import Share
from eval.policy_metrics import PolicyMetrics
from eval.table import recorded_text


@dataclass(frozen=True, slots=True)
class PolicyLabels:
    """What was asked, with which models and when the answers were recorded."""

    questions: int
    clauses: int
    model_id: str
    prompt_version: str
    first_recorded: date  # both in UTC
    last_recorded: date
    embedding_model_id: str
    passages_sent: int


def render_policy_section(labels: PolicyLabels, metrics: PolicyMetrics) -> str:
    sent, hits = labels.passages_sent, metrics.hits
    cost, latency = metrics.cost, metrics.latency
    return "\n".join(
        [
            "### Preguntas sobre la política de crédito",
            "",
            _header_line(labels, cost.calls),
            "",
            f"| Una cláusula aceptada está entre las {sent} primeras (hit@{sent}) | Preguntas |",
            "|---|---|",
            f"| Solo BM25 | {_count(hits.bm25)} |",
            f"| Solo embeddings | {_count(hits.embeddings)} |",
            f"| Híbrida, la que se usa para responder | {_count(hits.hybrid)} |",
            "",
            "| Resultado de las preguntas | Valor |",
            "|---|---|",
            f"| Respuestas correctas | {_count(metrics.correct)} |",
            "| Preguntas con respuesta en la política que no se respondieron "
            f"| {_count(metrics.not_answered)} |",
            "| Preguntas sin respuesta en la política, o que piden un cálculo, que no se "
            f"respondieron, como se esperaba | {_count(metrics.correctly_not_answered)} |",
            f"| **Respuestas incorrectas mostradas** | {_count(metrics.wrong_and_shown)} |",
            f"| Citas válidas antes de la comprobación | {_count(metrics.valid_citations)} |",
            "| Costo por pregunta, según los tokens grabados "
            f"| USD {cost.mean_usd:.6f} en promedio; "
            f"USD {cost.total_usd:.4f} en total ({cost.calls} llamadas) |",
            "| Tiempo de la llamada al modelo por pregunta, sin contar la recuperación "
            f"| p50 {latency.p50_ms:,} ms; p95 {latency.p95_ms:,} ms |",
        ]
    )


def _header_line(labels: PolicyLabels, calls: int) -> str:
    recorded = recorded_text(labels.first_recorded, labels.last_recorded)
    return (
        f"{labels.questions} preguntas sobre una política ficticia de {labels.clauses} cláusulas. "
        f"Modelo: `{labels.model_id}`. Prompt: `{labels.prompt_version}`. "
        f"Fecha de grabación: {recorded}. Llamadas al modelo: {calls}. "
        "Recuperación híbrida (BM25 y embeddings locales), que envía al modelo "
        f"{labels.passages_sent} cláusulas por pregunta. "
        f"Modelo de embeddings: `{labels.embedding_model_id}`."
    )


def _count(share: Share) -> str:
    return f"{share.count} de {share.total}"
