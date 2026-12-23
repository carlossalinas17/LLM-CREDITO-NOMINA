"""A synthetic corpus receipt with the figures of the spec, shared by the tests."""

import random
from datetime import date

from eval.corpus.identities import synthetic_employee, synthetic_employer
from eval.corpus.records import TRAVEL_EXPENSES, PayrollEntry, SyntheticReceipt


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


RECEIPT = receipt_from_seed(1)
