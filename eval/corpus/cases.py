"""Which receipts the corpus holds: 24 clean ones that cover every case, and 6 tampered.

Codes are keys of the SAT catalogs c_TipoPercepcion, c_TipoDeduccion and c_TipoOtroPago, read
on 2026-12-22 from https://github.com/phpcfdi/resources-sat-catalogs. Concepts are generic: the
catalog names public institutions, and the corpus must not.
"""

import calendar
import random
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from itertools import product

from eval.corpus.identities import synthetic_employee, synthetic_employer
from eval.corpus.records import (
    TAX_REFUND,
    TRAVEL_EXPENSES,
    PayrollEntry,
    PrintedReceipt,
    SyntheticReceipt,
    as_printed,
)
from eval.corpus.tamper import TAMPERINGS, Tampering

SEED = 20261222


class Case(StrEnum):
    OTHER_PAYMENTS_PRESENT = "other_payments_present"
    OTHER_PAYMENTS_ABSENT = "other_payments_absent"
    LOAN_CODE_009 = "loan_code_009"
    LOAN_CODE_010 = "loan_code_010"
    LOAN_CODE_011 = "loan_code_011"
    CODE_004_WITH_KEYWORD = "code_004_with_keyword"
    CODE_004_WITHOUT_KEYWORD = "code_004_without_keyword"
    EXTRAORDINARY_PAYROLL = "extraordinary_payroll"


@dataclass(frozen=True, slots=True)
class CorpusReceipt:
    """`source` goes to the XML and `printed` to the PDF. Only a tampering sets them apart."""

    id: str
    cases: tuple[Case, ...]  # empty when tampered: the cases are counted on clean receipts
    source: SyntheticReceipt
    printed: PrintedReceipt
    tampering: Tampering | None


@dataclass(frozen=True, slots=True)
class _Deduction:
    case: Case
    sat_code: str
    concept: str


@dataclass(frozen=True, slots=True)
class _Plan:
    """What sets one receipt apart. Its amounts, people and dates are drawn."""

    deductions: tuple[_Deduction, ...] = ()
    other_payment: tuple[str, str] | None = None  # SAT code and concept
    extraordinary: bool = False

    @property
    def cases(self) -> tuple[Case, ...]:
        paid = Case.OTHER_PAYMENTS_PRESENT if self.other_payment else Case.OTHER_PAYMENTS_ABSENT
        special = (Case.EXTRAORDINARY_PAYROLL,) if self.extraordinary else ()
        return (paid, *(deduction.case for deduction in self.deductions), *special)


_HOUSING_LOAN = _Deduction(Case.LOAN_CODE_009, "009", "PRÉSTAMO DE VIVIENDA")
_TRAVEL = (TRAVEL_EXPENSES, "VIÁTICOS")

_DEDUCTIONS = (
    (),
    (_HOUSING_LOAN,),
    (_Deduction(Case.LOAN_CODE_010, "010", "CRÉDITO DE VIVIENDA"),),
    (_Deduction(Case.LOAN_CODE_011, "011", "ABONO DE CRÉDITO AL CONSUMO"),),
    (_Deduction(Case.CODE_004_WITH_KEYWORD, "004", "PRÉSTAMO PERSONAL"),),
    (_Deduction(Case.CODE_004_WITHOUT_KEYWORD, "004", "CAJA DE AHORRO"),),
)
_OTHER_PAYMENTS = (None, _TRAVEL, (TAX_REFUND, "REINTEGRO DE ISR"))

_CLEAN_PLANS = (
    *(_Plan(deductions, other) for deductions, other in product(_DEDUCTIONS, _OTHER_PAYMENTS)),
    _Plan((_Deduction(Case.CODE_004_WITH_KEYWORD, "004", "PTMO. PERSONAL"),)),
    _Plan((_Deduction(Case.CODE_004_WITHOUT_KEYWORD, "004", "CUOTA DE COMEDOR"),)),
    _Plan(
        (
            _HOUSING_LOAN,
            _Deduction(Case.CODE_004_WITH_KEYWORD, "004", "AMORTIZACIÓN DE ADEUDO"),
        )
    ),
    *(_Plan(extraordinary=True) for _ in range(3)),
)
_TAMPERED_PLAN = _Plan((_HOUSING_LOAN,), _TRAVEL)

_EXTRA_EARNINGS = (
    ("010", "PREMIO DE PUNTUALIDAD"),
    ("028", "COMISIONES"),
    ("049", "PREMIO DE ASISTENCIA"),
)


def corpus_receipts(seed: int) -> tuple[CorpusReceipt, ...]:
    """Draw the whole corpus. The clean receipts come first."""
    plans: list[tuple[_Plan, Tampering | None]] = [(plan, None) for plan in _CLEAN_PLANS]
    plans += [(_TAMPERED_PLAN, tampering) for tampering in TAMPERINGS]
    return tuple(
        _corpus_receipt(seed, f"nomina-{number:03d}", plan, tampering)
        for number, (plan, tampering) in enumerate(plans, start=1)
    )


def _corpus_receipt(
    seed: int, receipt_id: str, plan: _Plan, tampering: Tampering | None
) -> CorpusReceipt:
    # One generator per receipt: adding a receipt later leaves the others as they were.
    source = _draw(plan, random.Random(f"{seed}:{receipt_id}"))
    printed = as_printed(source)
    if tampering is None:
        return CorpusReceipt(receipt_id, plan.cases, source, printed, None)
    return CorpusReceipt(receipt_id, (), source, tampering.apply(printed), tampering)


def _draw(plan: _Plan, rng: random.Random) -> SyntheticReceipt:
    employee, employer = synthetic_employee(rng), synthetic_employer(rng)
    start, end = _half_month(rng)
    base = rng.randrange(600_000, 2_500_000)

    def share(low: int, high: int) -> int:
        """An amount between low and high thousandths of the base."""
        return base * rng.randint(low, high) // 1000

    if plan.extraordinary:
        earnings = [PayrollEntry("002", "AGUINALDO", base)]
        deductions = [PayrollEntry("002", "ISR", share(60, 140))]
    else:
        extras = rng.sample(_EXTRA_EARNINGS, rng.randint(0, 2))
        earnings = [
            PayrollEntry("001", "SUELDO", base),
            *(PayrollEntry(code, concept, share(20, 80)) for code, concept in extras),
        ]
        deductions = [
            PayrollEntry("001", "SEGURIDAD SOCIAL", share(20, 30)),
            PayrollEntry("002", "ISR", share(60, 140)),
        ]
    deductions += [
        PayrollEntry(deduction.sat_code, deduction.concept, share(50, 150))
        for deduction in plan.deductions
    ]
    other_payments = (
        [PayrollEntry(*plan.other_payment, share(20, 60))] if plan.other_payment else []
    )
    return SyntheticReceipt(
        employee=employee,
        employer=employer,
        payroll_type="E" if plan.extraordinary else "O",
        period_start=start,
        period_end=end,
        earnings=tuple(earnings),
        deductions=tuple(deductions),
        other_payments=tuple(other_payments),
    )


def _half_month(rng: random.Random) -> tuple[date, date]:
    year, month = 2026, rng.randint(1, 11)
    if rng.random() < 0.5:
        return date(year, month, 1), date(year, month, 15)
    return date(year, month, 16), date(year, month, calendar.monthrange(year, month)[1])
