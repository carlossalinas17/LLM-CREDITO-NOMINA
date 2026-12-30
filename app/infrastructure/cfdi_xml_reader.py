"""Read the XML of a payroll receipt, a CFDI 4.0 with the nomina12 complement.

The file comes from outside, so it is parsed with defusedxml and any document type
declaration is refused: a CFDI has none, and entity expansion attacks need one.
"""

from collections.abc import Iterator
from datetime import date
from xml.etree.ElementTree import Element, ParseError

from defusedxml.ElementTree import fromstring

from app.core.money import Money
from app.core.receipt import (
    LineKind,
    PayrollLine,
    PayrollType,
    ReferenceReceipt,
    ReferenceUnreadable,
)

_CFDI = "{http://www.sat.gob.mx/cfd/4}"
_NOMINA = "{http://www.sat.gob.mx/nomina12}"

_PAYROLL_TYPES = {"O": PayrollType.ORDINARY, "E": PayrollType.EXTRAORDINARY}


def read_cfdi(content: bytes) -> ReferenceReceipt | ReferenceUnreadable:
    """Return the values of the XML, or ReferenceUnreadable when any of them is unusable.

    The cause is dropped: its message may repeat data of the receipt.
    """
    try:
        return _reference(fromstring(content, forbid_dtd=True))
    except (ParseError, LookupError, ValueError):
        # Malformed XML; a missing attribute or an unknown encoding or code; a missing or
        # repeated node, an invalid amount or date, or a construct that defusedxml forbids.
        return ReferenceUnreadable()


def _reference(root: Element) -> ReferenceReceipt:
    if root.attrib["TipoDeComprobante"] != "N":
        raise ValueError("not a payroll CFDI")
    employee = _only(root, f"{_CFDI}Receptor")
    payroll = _only(root, f"{_CFDI}Complemento/{_NOMINA}Nomina")
    return ReferenceReceipt(
        employee_name=employee.attrib["Nombre"],
        employee_rfc=employee.attrib["Rfc"],
        employee_curp=_only(payroll, f"{_NOMINA}Receptor").attrib["Curp"],
        employer_name=_only(root, f"{_CFDI}Emisor").attrib["Nombre"],
        period_start=date.fromisoformat(payroll.attrib["FechaInicialPago"]),
        period_end=date.fromisoformat(payroll.attrib["FechaFinalPago"]),
        payroll_type=_PAYROLL_TYPES[payroll.attrib["TipoNomina"]],
        total_earnings=_optional_amount(payroll, "TotalPercepciones"),
        total_deductions=_optional_amount(payroll, "TotalDeducciones"),
        net_pay=_amount(root, "Total"),
        total_other_payments=_optional_amount(payroll, "TotalOtrosPagos"),
        lines=tuple(_lines(payroll)),
    )


def _lines(payroll: Element) -> Iterator[PayrollLine]:
    for line in payroll.iterfind(f"{_NOMINA}Percepciones/{_NOMINA}Percepcion"):
        taxed, exempt = _amount(line, "ImporteGravado"), _amount(line, "ImporteExento")
        amount = Money(taxed.cents + exempt.cents)
        yield PayrollLine(LineKind.EARNING, line.attrib["Concepto"], amount)
    for line in payroll.iterfind(f"{_NOMINA}Deducciones/{_NOMINA}Deduccion"):
        yield PayrollLine(
            LineKind.DEDUCTION,
            line.attrib["Concepto"],
            _amount(line, "Importe"),
            sat_code=line.attrib["TipoDeduccion"],
        )
    for line in payroll.iterfind(f"{_NOMINA}OtrosPagos/{_NOMINA}OtroPago"):
        yield PayrollLine(LineKind.OTHER_PAYMENT, line.attrib["Concepto"], _amount(line, "Importe"))


def _only(parent: Element, path: str) -> Element:
    """Find the one node of that path. Taking the first of several would hide the others."""
    (node,) = parent.findall(path)
    return node


def _amount(node: Element, name: str) -> Money:
    amount = Money.from_text(node.attrib[name])
    if amount is None:
        raise ValueError("invalid amount")
    return amount


def _optional_amount(node: Element, name: str) -> Money | None:
    return _amount(node, name) if name in node.attrib else None
