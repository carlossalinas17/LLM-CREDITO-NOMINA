"""The results table of the README, in Spanish, and its place between two markers.

It has no clock, locale or path, so the same recordings give the same text on any machine.
"""

from dataclasses import dataclass
from datetime import date

from app.core.receipt import FieldName
from eval.metrics import FieldMetrics, Metrics, Share

_START = "<!-- results:start -->"
_END = "<!-- results:end -->"

_FIELD_LABELS = {
    FieldName.EMPLOYEE_NAME: "Nombre del empleado",
    FieldName.EMPLOYEE_RFC: "RFC del empleado",
    FieldName.EMPLOYEE_CURP: "CURP del empleado",
    FieldName.EMPLOYER_NAME: "Nombre del empleador",
    FieldName.PERIOD_START: "Inicio del periodo",
    FieldName.PERIOD_END: "Fin del periodo",
    FieldName.PAYROLL_TYPE: "Tipo de nómina",
    FieldName.TOTAL_EARNINGS: "Total de percepciones",
    FieldName.TOTAL_DEDUCTIONS: "Total de deducciones",
    FieldName.NET_PAY: "Neto a pagar",
    FieldName.EARNING_LINES: "Renglones de percepciones",
    FieldName.DEDUCTION_LINES: "Renglones de deducciones",
    FieldName.TOTAL_OTHER_PAYMENTS: "Total de otros pagos",
    FieldName.OTHER_PAYMENT_LINES: "Renglones de otros pagos",
}


class ResultsNotPublished(Exception):
    """The table is not current or cannot be published. The message has no data of a receipt."""


@dataclass(frozen=True, slots=True)
class RunLabels:
    """What was measured, with which model and when it was recorded."""

    receipts: int
    seed: int
    layouts: tuple[str, ...]
    has_scans: bool
    model_id: str
    prompt_version: str
    first_recorded: date  # both in UTC
    last_recorded: date


def render_table(labels: RunLabels, metrics: Metrics) -> str:
    fields = [_field_row(name, metrics.fields[name]) for name in FieldName]
    review, tampered = metrics.receipts_in_review, metrics.tampered_detected
    cost, latency = metrics.cost, metrics.latency
    lines = [
        _header_line(labels),
        "",
        "| Campo | Valores | Exactitud | Enviados a revisión | Erróneos no enviados a revisión |",
        "|---|---:|---:|---:|---:|",
        *fields,
        "",
        "| Resultado del corpus | Valor |",
        "|---|---|",
        f"| Recibos sin alterar enviados a revisión | {_count(review)} ({_percent(review)}) |",
        f"| Recibos alterados detectados | {_count(tampered)} |",
        f"| Costo por documento, según los tokens grabados | USD {cost.mean_usd:.6f} en promedio; "
        f"USD {cost.total_usd:.4f} en total ({cost.calls} llamadas) |",
        "| Tiempo de la llamada al modelo por documento, sin contar la lectura del PDF "
        f"| p50 {latency.p50_ms:,} ms; p95 {latency.p95_ms:,} ms |",
    ]
    if not labels.has_scans:
        lines += ["", "**Solo se evaluaron PDF digitales**: el corpus no contiene escaneos."]
    return "\n".join(lines)


def replace_table(readme: str, table: str) -> str:
    """Put the table between the markers and leave the rest of the text as it is."""
    before, _, rest = readme.partition(_START)
    _, _, after = rest.partition(_END)
    if readme.count(_START) != 1 or readme.count(_END) != 1 or _END in before:
        raise ResultsNotPublished(f"the README needs one {_START} followed by one {_END}")
    return f"{before}{_START}\n\n{table}\n\n{_END}{after}"


def recorded_text(first: date, last: date) -> str:
    return f"{first} (UTC)" if first == last else f"{first} a {last} (UTC)"


def _header_line(labels: RunLabels) -> str:
    layouts = "diseño" if len(labels.layouts) == 1 else "diseños"
    recorded = recorded_text(labels.first_recorded, labels.last_recorded)
    return (
        f"Corpus: {labels.receipts} recibos sintéticos "
        f"(semilla {labels.seed}, {layouts} {', '.join(labels.layouts)}). "
        f"Modelo: `{labels.model_id}`. Prompt: `{labels.prompt_version}`. "
        f"Fecha de grabación: {recorded}."
    )


def _field_row(name: FieldName, field: FieldMetrics) -> str:
    shares = (field.accuracy, field.in_review, field.wrong_accepted)
    percentages = " | ".join(_percent(share) for share in shares)
    return f"| {_FIELD_LABELS[name]} | {field.accuracy.total} | {percentages} |"


def _count(share: Share) -> str:
    return f"{share.count} de {share.total}"


def _percent(share: Share) -> str:
    return "n/d" if share.percent is None else f"{share.percent:.1f}%"
