"""The plain values of one synthetic receipt. The XML and the PDF are both rendered from it."""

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
    """Totals are derived from the lines; the total of an empty section is None, not zero."""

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


def _total(entries: tuple[PayrollEntry, ...]) -> int | None:
    return sum(entry.cents for entry in entries) if entries else None
