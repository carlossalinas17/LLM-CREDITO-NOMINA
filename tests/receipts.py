"""A clean synthetic receipt and its source text, shared by the rule tests.

The identities are invented and carry an impossible birth date. Tests change one
thing at a time with `dataclasses.replace`.
"""

from datetime import date

from app.core.document import DocumentText
from app.core.money import Money
from app.core.receipt import ExtractedField, FieldName, LineKind, PayrollLine, PayrollType, Receipt
from app.core.review import Finding
from app.core.validation.rule import RuleContext, ValidationRule

SOURCE_TEXT = """\
MANUFACTURAS ZYLTHERÁ
EMPLEADO: XANDREL ZUVANDRI QUELTAR
RFC: ZUQX850230AB4 CURP: ZUQX850230HDFRRL07
PERIODO DEL 2026-11-01 AL 2026-11-15
NÓMINA ORDINARIA
SUELDO 12,500.00
002 ISR 900.00
004 PRÉSTAMO 2,000.00
VIÁTICOS 400.00
TOTAL PERCEPCIONES 12,500.00
TOTAL DEDUCCIONES 2,900.00
TOTAL OTROS PAGOS 400.00
NETO A PAGAR 10,000.00
"""


def _text(name: FieldName, raw: str) -> ExtractedField[str]:
    return ExtractedField(name, raw, value=raw, evidence=raw)


def _date(name: FieldName, value: date) -> ExtractedField[date]:
    return ExtractedField(name, str(value), value, "PERIODO DEL 2026-11-01 AL 2026-11-15")


def _total(name: FieldName, label: str, printed: str, cents: int) -> ExtractedField[Money]:
    return ExtractedField(name, printed, Money(cents), evidence=f"{label} {printed}")


def _line(
    kind: LineKind, concept: str, printed: str, cents: int, sat_code: str | None = None
) -> PayrollLine:
    evidence = " ".join(part for part in (sat_code, concept, printed) if part)
    return PayrollLine(kind, concept, Money(cents), sat_code, printed, evidence)


CLEAN_RECEIPT = Receipt(
    employee_name=_text(FieldName.EMPLOYEE_NAME, "XANDREL ZUVANDRI QUELTAR"),
    employee_rfc=_text(FieldName.EMPLOYEE_RFC, "ZUQX850230AB4"),
    employee_curp=_text(FieldName.EMPLOYEE_CURP, "ZUQX850230HDFRRL07"),
    employer_name=_text(FieldName.EMPLOYER_NAME, "MANUFACTURAS ZYLTHERÁ"),
    period_start=_date(FieldName.PERIOD_START, date(2026, 11, 1)),
    period_end=_date(FieldName.PERIOD_END, date(2026, 11, 15)),
    payroll_type=ExtractedField(
        FieldName.PAYROLL_TYPE, "ORDINARIA", PayrollType.ORDINARY, "NÓMINA ORDINARIA"
    ),
    total_earnings=_total(FieldName.TOTAL_EARNINGS, "TOTAL PERCEPCIONES", "12,500.00", 1_250_000),
    total_deductions=_total(FieldName.TOTAL_DEDUCTIONS, "TOTAL DEDUCCIONES", "2,900.00", 290_000),
    net_pay=_total(FieldName.NET_PAY, "NETO A PAGAR", "10,000.00", 1_000_000),
    total_other_payments=_total(
        FieldName.TOTAL_OTHER_PAYMENTS, "TOTAL OTROS PAGOS", "400.00", 40_000
    ),
    lines=(
        _line(LineKind.EARNING, "SUELDO", "12,500.00", 1_250_000),
        _line(LineKind.DEDUCTION, "ISR", "900.00", 90_000, sat_code="002"),
        _line(LineKind.DEDUCTION, "PRÉSTAMO", "2,000.00", 200_000, sat_code="004"),
        _line(LineKind.OTHER_PAYMENT, "VIÁTICOS", "400.00", 40_000),
    ),
)


def findings_of(rule: ValidationRule, receipt: Receipt, source: str = SOURCE_TEXT) -> list[Finding]:
    return list(rule.check(RuleContext(receipt, DocumentText(source))))
