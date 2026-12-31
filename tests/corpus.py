"""Synthetic corpus material shared by the tests.

A receipt with the figures of the spec, small PDFs, and the extraction that a model
without errors would return for a printed receipt.
"""

import io
import random
import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from app.core.receipt import FieldName, LineKind, RawExtraction, RawField, RawLine
from app.settings import DATA_DIR
from eval.corpus.build import build_corpus
from eval.corpus.identities import synthetic_employee, synthetic_employer
from eval.corpus.records import (
    TRAVEL_EXPENSES,
    PayrollEntry,
    PrintedReceipt,
    SyntheticReceipt,
    as_printed,
)
from tests.receipts import CLEAN_EXTRACTION


def receipt_from_seed(seed: int) -> SyntheticReceipt:
    rng = random.Random(seed)
    return SyntheticReceipt(
        employee=synthetic_employee(rng),
        employer=synthetic_employer(rng),
        payroll_type="O",
        period_start=date(2026, 11, 1),
        period_end=date(2026, 11, 15),
        earnings=(PayrollEntry("001", "SUELDO", 1_250_000),),
        deductions=(
            PayrollEntry("002", "ISR", 90_000),
            PayrollEntry("004", "PRÉSTAMO", 200_000),
        ),
        other_payments=(PayrollEntry(TRAVEL_EXPENSES, "VIÁTICOS", 40_000),),
    )


def copy_of_data(target: Path) -> Path:
    """The committed data, with the samples generated now: git ignores their files."""
    shutil.copytree(DATA_DIR, target, ignore=shutil.ignore_patterns("corpus"))
    build_corpus(target)
    return target


RECEIPT = receipt_from_seed(1)
PRINTED = as_printed(RECEIPT)


def pdf_with_pages(*pages: str, password: str | None = None) -> bytes:
    """A PDF with one line of text per page. An empty text gives a blank page."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1, encrypt=password)
    for text in pages:
        if text:
            canvas.drawString(72, 700, text)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def extraction_of(receipt: PrintedReceipt) -> RawExtraction:
    """Every value as layout A prints it. The evidence of a line is its whole row."""
    printed = {
        FieldName.EMPLOYEE_NAME: receipt.employee.name,
        FieldName.EMPLOYEE_RFC: receipt.employee.rfc,
        FieldName.EMPLOYEE_CURP: receipt.employee.curp,
        FieldName.EMPLOYER_NAME: receipt.employer.name,
        FieldName.PERIOD_START: f"{receipt.period_start:%d/%m/%Y}",
        FieldName.PERIOD_END: f"{receipt.period_end:%d/%m/%Y}",
        FieldName.PAYROLL_TYPE: {"O": "ORDINARIA", "E": "EXTRAORDINARIA"}[receipt.payroll_type],
        FieldName.TOTAL_EARNINGS: _amount(receipt.total_earnings),
        FieldName.TOTAL_DEDUCTIONS: _amount(receipt.total_deductions),
        FieldName.NET_PAY: _amount(receipt.net_pay),
        FieldName.TOTAL_OTHER_PAYMENTS: _amount(receipt.total_other_payments),
    }
    return RawExtraction(
        header={name: RawField(value, evidence=value) for name, value in printed.items()},
        lines=tuple(_lines(receipt)),
        meta=CLEAN_EXTRACTION.meta,
    )


def _lines(receipt: PrintedReceipt) -> Iterator[RawLine]:
    for kind, entries in (
        (LineKind.EARNING, receipt.earnings),
        (LineKind.DEDUCTION, receipt.deductions),
        (LineKind.OTHER_PAYMENT, receipt.other_payments),
    ):
        for entry in entries:
            code = entry.sat_code if kind is LineKind.DEDUCTION else None
            amount = _amount(entry.cents)
            row = " ".join(part for part in (code, entry.concept, amount) if part)
            yield RawLine(kind, code, entry.concept, amount, evidence=row)


def _amount(cents: int | None) -> str | None:
    return None if cents is None else f"{cents / 100:,.2f}"
