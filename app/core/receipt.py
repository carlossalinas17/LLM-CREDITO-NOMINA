"""Receipt entities: the raw extraction, the receipt under review and the XML reference."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from app.core.money import Money


class FieldName(StrEnum):
    """Every field of the extraction schema."""

    EMPLOYEE_NAME = "employee_name"
    EMPLOYEE_RFC = "employee_rfc"
    EMPLOYEE_CURP = "employee_curp"
    EMPLOYER_NAME = "employer_name"
    PERIOD_START = "period_start"
    PERIOD_END = "period_end"
    PAYROLL_TYPE = "payroll_type"
    TOTAL_EARNINGS = "total_earnings"
    TOTAL_DEDUCTIONS = "total_deductions"
    NET_PAY = "net_pay"
    EARNING_LINES = "earning_lines"
    DEDUCTION_LINES = "deduction_lines"
    TOTAL_OTHER_PAYMENTS = "total_other_payments"
    OTHER_PAYMENT_LINES = "other_payment_lines"


# Required in every receipt; Receipt.required_fields adds what one receipt also needs.
REQUIRED_FIELDS = frozenset(FieldName) - {
    FieldName.TOTAL_OTHER_PAYMENTS,
    FieldName.OTHER_PAYMENT_LINES,
}


class PayrollType(StrEnum):
    ORDINARY = "ordinary"
    EXTRAORDINARY = "extraordinary"


class LineKind(StrEnum):
    """The list a line was printed in; the value is the name of that field."""

    EARNING = FieldName.EARNING_LINES
    DEDUCTION = FieldName.DEDUCTION_LINES
    OTHER_PAYMENT = FieldName.OTHER_PAYMENT_LINES

    @property
    def field(self) -> FieldName:
        return FieldName(self.value)


@dataclass(frozen=True, slots=True)
class RawField:
    """A value exactly as the extractor returned it."""

    value: str | None
    evidence: str | None


@dataclass(frozen=True, slots=True)
class RawLine:
    kind: LineKind
    sat_code: str | None
    concept: str | None
    amount: str | None
    evidence: str | None


@dataclass(frozen=True, slots=True)
class ExtractionMeta:
    """Which model answered and what the call cost, also kept for a rejected response."""

    model_id: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


@dataclass(frozen=True, slots=True)
class RawExtraction:
    """Unparsed strings only. A field missing from `header` was not printed."""

    header: Mapping[FieldName, RawField]
    lines: tuple[RawLine, ...]
    meta: ExtractionMeta


@dataclass(frozen=True, slots=True)
class ExtractedField[T]:
    """A field with its printed text, its typed value and the fragment that supports it."""

    name: FieldName
    raw: str | None = None
    value: T | None = None
    evidence: str | None = None

    def __post_init__(self) -> None:
        if self.is_absent and self.value is not None:
            raise ValueError(f"{self.name} has a value but no printed text")

    @property
    def is_absent(self) -> bool:
        return not (self.raw or "").strip()


@dataclass(frozen=True, slots=True)
class PayrollLine:
    """One printed line. Only deduction lines carry a SAT code."""

    kind: LineKind
    concept: str | None
    amount: Money | None
    sat_code: str | None = None
    printed_amount: str | None = None
    evidence: str | None = None

    @property
    def printed_values(self) -> tuple[str | None, ...]:
        """The values the schema requires for this kind of line, as printed."""
        if self.kind is LineKind.DEDUCTION:
            return self.sat_code, self.concept, self.printed_amount
        return self.concept, self.printed_amount


@dataclass(frozen=True, slots=True)
class Receipt:
    employee_name: ExtractedField[str]
    employee_rfc: ExtractedField[str]
    employee_curp: ExtractedField[str]
    employer_name: ExtractedField[str]
    period_start: ExtractedField[date]
    period_end: ExtractedField[date]
    payroll_type: ExtractedField[PayrollType]
    total_earnings: ExtractedField[Money]
    total_deductions: ExtractedField[Money]
    net_pay: ExtractedField[Money]
    total_other_payments: ExtractedField[Money]
    lines: tuple[PayrollLine, ...]

    @property
    def header(self) -> tuple[ExtractedField[object], ...]:
        """Every field except the lines."""
        return (
            self.employee_name,
            self.employee_rfc,
            self.employee_curp,
            self.employer_name,
            self.period_start,
            self.period_end,
            self.payroll_type,
            self.total_earnings,
            self.total_deductions,
            self.net_pay,
            self.total_other_payments,
        )

    @property
    def required_fields(self) -> frozenset[FieldName]:
        """An optional field is required once printed, and the lines also with their total."""
        if not self.total_other_payments.is_absent:
            return frozenset(FieldName)
        if self.lines_of(LineKind.OTHER_PAYMENT):
            return REQUIRED_FIELDS | {FieldName.OTHER_PAYMENT_LINES}
        return REQUIRED_FIELDS

    def lines_of(self, kind: LineKind) -> tuple[PayrollLine, ...]:
        return tuple(line for line in self.lines if line.kind is kind)


@dataclass(frozen=True, slots=True)
class ReferenceReceipt:
    """Values of the XML, without evidence. The three totals are optional in nomina12."""

    employee_name: str
    employee_rfc: str
    employee_curp: str
    employer_name: str
    period_start: date
    period_end: date
    payroll_type: PayrollType
    total_earnings: Money | None
    total_deductions: Money | None
    net_pay: Money
    total_other_payments: Money | None
    lines: tuple[PayrollLine, ...]


@dataclass(frozen=True, slots=True)
class ReferenceUnreadable:
    """Stands in for an XML that was supplied but could not be parsed."""
