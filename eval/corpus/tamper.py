"""Six ways to falsify a printed receipt, each labelled with the review it must cause.

Only the PDF changes: the XML keeps the true values. Each function expects an ordinary
receipt whose last deduction is a loan.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from app.core.receipt import FieldName
from eval.corpus.records import PrintedReceipt

_RAISE = 100_000  # cents added to a falsified amount


@dataclass(frozen=True, slots=True)
class Tampering:
    kind: str
    apply: Callable[[PrintedReceipt], PrintedReceipt]
    fields: tuple[FieldName, ...]  # the fields expected in review
    rule: str  # the rule expected to catch them
    supply_reference: bool = False  # True when only the comparison with the XML can catch it


def _alter_net_pay(receipt: PrintedReceipt) -> PrintedReceipt:
    return replace(receipt, net_pay=receipt.net_pay + _RAISE)


def _break_rfc_check_digit(receipt: PrintedReceipt) -> PrintedReceipt:
    rfc = receipt.employee.rfc
    wrong = "1" if rfc[-1] == "0" else "0"
    return replace(receipt, employee=replace(receipt.employee, rfc=rfc[:-1] + wrong))


def _malform_curp(receipt: PrintedReceipt) -> PrintedReceipt:
    """Set the birth month to 13, which the pattern of the CURP excludes."""
    curp = receipt.employee.curp
    return replace(receipt, employee=replace(receipt.employee, curp=f"{curp[:6]}13{curp[8:]}"))


def _invert_period(receipt: PrintedReceipt) -> PrintedReceipt:
    return replace(receipt, period_start=receipt.period_end, period_end=receipt.period_start)


def _drop_loan_line(receipt: PrintedReceipt) -> PrintedReceipt:
    return replace(receipt, deductions=receipt.deductions[:-1])


def _raise_salary(receipt: PrintedReceipt) -> PrintedReceipt:
    """Raise the salary, its total and the net pay alike, so the receipt still adds up."""
    salary, *others = receipt.earnings
    return replace(
        receipt,
        earnings=(replace(salary, cents=salary.cents + _RAISE), *others),
        total_earnings=(receipt.total_earnings or 0) + _RAISE,
        net_pay=receipt.net_pay + _RAISE,
    )


TAMPERINGS = (
    Tampering(
        "net_pay_altered",
        _alter_net_pay,
        (
            FieldName.TOTAL_EARNINGS,
            FieldName.TOTAL_OTHER_PAYMENTS,
            FieldName.TOTAL_DEDUCTIONS,
            FieldName.NET_PAY,
        ),
        rule="net_pay",
    ),
    Tampering(
        "rfc_check_digit_broken", _break_rfc_check_digit, (FieldName.EMPLOYEE_RFC,), rule="rfc"
    ),
    Tampering("curp_malformed", _malform_curp, (FieldName.EMPLOYEE_CURP,), rule="curp"),
    Tampering(
        "period_inverted",
        _invert_period,
        (FieldName.PERIOD_START, FieldName.PERIOD_END),
        rule="period",
    ),
    Tampering(
        "deduction_line_dropped",
        _drop_loan_line,
        (FieldName.TOTAL_DEDUCTIONS, FieldName.DEDUCTION_LINES),
        rule="line_totals",
    ),
    Tampering(
        "amount_differs_from_xml",
        _raise_salary,
        (FieldName.TOTAL_EARNINGS, FieldName.EARNING_LINES, FieldName.NET_PAY),
        rule="reference",
        supply_reference=True,
    ),
)
