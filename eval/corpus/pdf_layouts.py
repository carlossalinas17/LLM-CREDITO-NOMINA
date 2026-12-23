"""Print a synthetic receipt as a digital PDF.

Everything is drawn row by row, so the text layer keeps the reading order. The printed
forms are the ones that app/core/normalization.py accepts.
"""

import io
from collections.abc import Sequence
from datetime import date

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from eval.corpus.records import PayrollEntry, SyntheticReceipt

_NOTICE = "DOCUMENTO SINTÉTICO, SIN VALIDEZ FISCAL"
_PAYROLL_TYPES = {"O": "ORDINARIA", "E": "EXTRAORDINARIA"}

_FONT, _BOLD, _FONT_SIZE = "Helvetica", "Helvetica-Bold", 10
_LEFT, _CONCEPT, _RIGHT = 60, 130, 550  # x of the code, the concept and the end of the amount
_TOP, _ROW_HEIGHT = 730, 18


class _Page:
    """A page filled from top to bottom, one row at a time."""

    def __init__(self, canvas: Canvas) -> None:
        self._canvas = canvas
        self._y = _TOP

    def row(self, *cells: tuple[int, str], amount: str | None = None, font: str = _FONT) -> None:
        self._canvas.setFont(font, _FONT_SIZE)
        for x, text in cells:
            self._canvas.drawString(x, self._y, text)
        if amount is not None:
            self._canvas.drawRightString(_RIGHT, self._y, amount)
        self._y -= _ROW_HEIGHT


def render_layout_a(receipt: SyntheticReceipt) -> bytes:
    """Render one page. The same receipt always gives the same bytes."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=LETTER, invariant=1)  # no timestamp, no random id
    page = _Page(canvas)
    page.row((_LEFT, "RECIBO DE NÓMINA"), font=_BOLD)
    page.row((_LEFT, _NOTICE))
    page.row((_LEFT, f"EMPRESA: {receipt.employer.name}"))
    page.row((_LEFT, f"RFC DE LA EMPRESA: {receipt.employer.rfc}"))
    page.row((_LEFT, f"EMPLEADO: {receipt.employee.name}"))
    page.row((_LEFT, f"RFC: {receipt.employee.rfc}"))
    page.row((_LEFT, f"CURP: {receipt.employee.curp}"))
    page.row((_LEFT, f"PERIODO: DEL {_date(receipt.period_start)} AL {_date(receipt.period_end)}"))
    page.row((_LEFT, f"TIPO DE NÓMINA: {_PAYROLL_TYPES[receipt.payroll_type]}"))
    _section(page, "PERCEPCIONES", receipt.earnings, receipt.total_earnings)
    _section(page, "DEDUCCIONES", receipt.deductions, receipt.total_deductions, with_codes=True)
    _section(page, "OTROS PAGOS", receipt.other_payments, receipt.total_other_payments)
    page.row((_LEFT, "NETO A PAGAR"), amount=_amount(receipt.net_pay), font=_BOLD)
    canvas.save()
    return buffer.getvalue()


def _section(
    page: _Page,
    title: str,
    entries: Sequence[PayrollEntry],
    total: int | None,
    *,
    with_codes: bool = False,
) -> None:
    """Print a list and its total. A section without a total is left out."""
    if total is None:
        return
    page.row((_LEFT, title), font=_BOLD)
    for entry in entries:
        code = [(_LEFT, entry.sat_code)] if with_codes else []
        page.row(*code, (_CONCEPT, entry.concept), amount=_amount(entry.cents))
    page.row((_LEFT, f"TOTAL {title}"), amount=_amount(total))


def _date(value: date) -> str:
    return f"{value:%d/%m/%Y}"


def _amount(cents: int) -> str:
    return f"{cents // 100:,}.{cents % 100:02d}"
