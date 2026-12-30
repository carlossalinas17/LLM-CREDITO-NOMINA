"""Normalization: the printed strings of an extraction become a typed receipt.

Nothing is guessed or corrected. Text that does not fit its format keeps no value and
gets a finding. Text that was not printed gets none: the evidence rule decides whether
it was required.
"""

import re
from collections.abc import Callable, Iterator
from datetime import date

from app.core.money import Money
from app.core.receipt import (
    ExtractedField,
    FieldName,
    LineKind,
    PayrollLine,
    PayrollType,
    RawExtraction,
    RawField,
    RawLine,
    Receipt,
)
from app.core.review import Finding, ReviewReason
from app.core.words import folded_words

_RULE = "normalization"

_NOT_PRINTED = RawField(value=None, evidence=None)

# Room for $999,999,999,999.99. It also keeps int() far from its limit of 4,300 digits,
# past which it raises.
_MAX_AMOUNT_LENGTH = 20

# ISO, or the day-first order used in Mexico. Month-first is never assumed.
_DATE_FORMATS = (
    re.compile(r"(?P<year>[0-9]{4})-(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"),
    re.compile(r"(?P<day>[0-9]{2})/(?P<month>[0-9]{2})/(?P<year>[0-9]{4})"),
)

# The whole text has to match, so "EXTRA ORDINARIA" is not read as ordinary.
# O and E are the keys of the SAT catalog c_TipoNomina.
_PAYROLL_TYPES = {
    "O": PayrollType.ORDINARY,
    "ORDINARIA": PayrollType.ORDINARY,
    "O ORDINARIA": PayrollType.ORDINARY,
    "NOMINA ORDINARIA": PayrollType.ORDINARY,
    "E": PayrollType.EXTRAORDINARY,
    "EXTRAORDINARIA": PayrollType.EXTRAORDINARY,
    "E EXTRAORDINARIA": PayrollType.EXTRAORDINARY,
    "NOMINA EXTRAORDINARIA": PayrollType.EXTRAORDINARY,
}

_SAT_CODE = re.compile(r"[0-9]{3}")


def normalize(raw: RawExtraction) -> tuple[Receipt, tuple[Finding, ...]]:
    """Build the typed receipt and report every printed value that could not be read."""

    def field[T](name: FieldName, parse: Callable[[str], T | None]) -> ExtractedField[T]:
        printed = raw.header.get(name, _NOT_PRINTED)
        return ExtractedField(name, printed.value, _read(printed.value, parse), printed.evidence)

    receipt = Receipt(
        employee_name=field(FieldName.EMPLOYEE_NAME, _text),
        employee_rfc=field(FieldName.EMPLOYEE_RFC, _text),
        employee_curp=field(FieldName.EMPLOYEE_CURP, _text),
        employer_name=field(FieldName.EMPLOYER_NAME, _text),
        period_start=field(FieldName.PERIOD_START, _date),
        period_end=field(FieldName.PERIOD_END, _date),
        payroll_type=field(FieldName.PAYROLL_TYPE, _payroll_type),
        total_earnings=field(FieldName.TOTAL_EARNINGS, _amount),
        total_deductions=field(FieldName.TOTAL_DEDUCTIONS, _amount),
        net_pay=field(FieldName.NET_PAY, _amount),
        total_other_payments=field(FieldName.TOTAL_OTHER_PAYMENTS, _amount),
        lines=tuple(_line(line) for line in raw.lines),
    )
    return receipt, tuple(_findings(receipt))


def _line(raw: RawLine) -> PayrollLine:
    return PayrollLine(
        kind=raw.kind,
        concept=_read(raw.concept, _text),
        amount=_read(raw.amount, _amount),
        sat_code=_read(raw.sat_code, _text),
        printed_amount=raw.amount,
        evidence=raw.evidence,
    )


def _findings(receipt: Receipt) -> Iterator[Finding]:
    for field in receipt.header:
        if not field.is_absent and field.value is None:
            yield Finding(field.name, ReviewReason.UNPARSED_VALUE, _RULE)
    for kind in LineKind:
        for position, line in enumerate(receipt.lines_of(kind)):
            if _has_unread_part(line):
                yield Finding(kind.field, ReviewReason.UNPARSED_VALUE, _RULE, line=position)


def _has_unread_part(line: PayrollLine) -> bool:
    """A misread SAT code counts: it would hide a loan and overstate the capacity."""
    if line.amount is None and (line.printed_amount or "").strip():
        return True
    return line.sat_code is not None and _SAT_CODE.fullmatch(line.sat_code) is None


def _read[T](printed: str | None, parse: Callable[[str], T | None]) -> T | None:
    """Parse the text without its surrounding whitespace. Blank text was not printed."""
    trimmed = (printed or "").strip()
    return parse(trimmed) if trimmed else None


def _text(printed: str) -> str:
    return " ".join(printed.split())


def _amount(printed: str) -> Money | None:
    # Receipts often print "$ 10,000.00". A space anywhere else is left to fail.
    if printed.startswith("$"):
        printed = "$" + printed[1:].lstrip()
    return Money.from_text(printed) if len(printed) <= _MAX_AMOUNT_LENGTH else None


def _date(printed: str) -> date | None:
    for date_format in _DATE_FORMATS:
        if match := date_format.fullmatch(printed):
            try:
                return date(int(match["year"]), int(match["month"]), int(match["day"]))
            except ValueError:  # an impossible date, such as February 30
                return None
    return None


def _payroll_type(printed: str) -> PayrollType | None:
    return _PAYROLL_TYPES.get(" ".join(folded_words(printed)))
