"""The plain values of one synthetic receipt, and the copy of them that its PDF prints."""

from dataclasses import dataclass
from datetime import date

from eval.corpus.identities import Employee, Employer

# SAT catalog c_TipoOtroPago, read on 2026-12-22 from its open-source copy:
# https://github.com/phpcfdi/resources-sat-catalogs (database/data/nomina_tipos_otros_pagos.sql)
TAX_REFUND = "001"  # Reintegro de ISR retenido en exceso
TRAVEL_EXPENSES = "003"  # Viáticos (entregados al trabajador)


@dataclass(frozen=True, slots=True)
class PayrollEntry:
    """One line. The code belongs to the SAT catalog of the section the line is in."""

    sat_code: str
    concept: str
    cents: int


@dataclass(frozen=True, slots=True)
class SyntheticReceipt:
    """The true values, which the XML holds.

    Totals are derived from the lines; the total of an empty section is None, not zero.
    """

    employee: Employee
    employer: Employer
    payroll_type: str  # SAT catalog c_TipoNomina: O (ordinary) or E (extraordinary)
    period_start: date
    period_end: date
    earnings: tuple[PayrollEntry, ...]
    deductions: tuple[PayrollEntry, ...]
    other_payments: tuple[PayrollEntry, ...]

    @property
    def total_earnings(self) -> int | None:
        return _total(self.earnings)

    @property
    def total_deductions(self) -> int | None:
        return _total(self.deductions)

    @property
    def total_other_payments(self) -> int | None:
        return _total(self.other_payments)

    @property
    def subtotal(self) -> int:
        return (self.total_earnings or 0) + (self.total_other_payments or 0)

    @property
    def net_pay(self) -> int:
        return self.subtotal - (self.total_deductions or 0)


@dataclass(frozen=True, slots=True)
class PrintedReceipt:
    """What the PDF shows. Totals are plain values, so a tampered receipt can print a wrong one."""

    employee: Employee
    employer: Employer
    payroll_type: str
    period_start: date
    period_end: date
    earnings: tuple[PayrollEntry, ...]
    deductions: tuple[PayrollEntry, ...]
    other_payments: tuple[PayrollEntry, ...]
    total_earnings: int | None
    total_deductions: int | None
    total_other_payments: int | None
    net_pay: int


def as_printed(receipt: SyntheticReceipt) -> PrintedReceipt:
    """Copy the true values, for a receipt that prints them all correctly."""
    return PrintedReceipt(
        employee=receipt.employee,
        employer=receipt.employer,
        payroll_type=receipt.payroll_type,
        period_start=receipt.period_start,
        period_end=receipt.period_end,
        earnings=receipt.earnings,
        deductions=receipt.deductions,
        other_payments=receipt.other_payments,
        total_earnings=receipt.total_earnings,
        total_deductions=receipt.total_deductions,
        total_other_payments=receipt.total_other_payments,
        net_pay=receipt.net_pay,
    )


def _total(entries: tuple[PayrollEntry, ...]) -> int | None:
    return sum(entry.cents for entry in entries) if entries else None
