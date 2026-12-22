"""Configuration of the demo, passed to the core by whoever wires it."""

from app.core.capacity import CapacityPolicy

# An invented policy, for illustration only: it belongs to no real lender.
# The codes are keys of the SAT catalog c_TipoDeduccion. ABONO, AHORRO, CUOTA and
# SEGURO are left out of the keywords on purpose: they are ambiguous or not a debt.
CAPACITY_POLICY = CapacityPolicy(
    cap_basis_points=4000,
    loan_codes=frozenset({"009", "010", "011"}),
    keyword_code="004",
    keyword_prefixes=("PRESTAM", "CREDIT", "FINANCIAM", "AMORTIZ", "ADEUD", "MUTUO"),
    keywords=frozenset({"PTMO", "CRED"}),
)
