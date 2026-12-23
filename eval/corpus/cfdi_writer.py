"""Write a synthetic receipt as a CFDI 4.0 with the nomina12 complement.

The document is unsigned on purpose: it has no seal, no certificate and no fiscal folio.
Apart from those, it carries the attributes that the SAT schemas cfdv40.xsd and nomina12.xsd
require, plus the ones that hold a value of the receipt.
"""

import xml.etree.ElementTree as ET

from eval.corpus.records import PayrollEntry, SyntheticReceipt

_CFDI = "http://www.sat.gob.mx/cfd/4"
_NOMINA = "http://www.sat.gob.mx/nomina12"
ET.register_namespace("cfdi", _CFDI)
ET.register_namespace("nomina12", _NOMINA)

_NOTICE = "SYNTHETIC TEST DATA: unsigned, not a tax document"
_POSTAL_CODE = "00000"  # no real address


def write_cfdi(receipt: SyntheticReceipt) -> bytes:
    """Render the XML. The same receipt always gives the same bytes."""
    subtotal, discount = _amount(receipt.subtotal), _amount(receipt.total_deductions)
    root = ET.Element(f"{{{_CFDI}}}Comprobante")
    root.append(ET.Comment(_NOTICE))
    _set(
        root,
        Version="4.0",
        Serie="SINTETICO",
        Fecha=f"{receipt.period_end}T12:00:00",
        SubTotal=subtotal,
        Descuento=discount,
        Moneda="MXN",
        Total=_amount(receipt.net_pay),
        TipoDeComprobante="N",
        Exportacion="01",
        MetodoPago="PUE",
        LugarExpedicion=_POSTAL_CODE,
    )
    _add(
        root,
        _CFDI,
        "Emisor",
        Rfc=receipt.employer.rfc,
        Nombre=receipt.employer.name,
        RegimenFiscal="601",
    )
    _add(
        root,
        _CFDI,
        "Receptor",
        Rfc=receipt.employee.rfc,
        Nombre=receipt.employee.name,
        DomicilioFiscalReceptor=_POSTAL_CODE,
        RegimenFiscalReceptor="605",
        UsoCFDI="CN01",
    )
    _add(
        _add(root, _CFDI, "Conceptos"),
        _CFDI,
        "Concepto",
        ClaveProdServ="84111505",
        Cantidad="1",
        ClaveUnidad="ACT",
        Descripcion="Pago de nómina",
        ValorUnitario=subtotal,
        Importe=subtotal,
        Descuento=discount,
        ObjetoImp="01",
    )
    _add_payroll(_add(root, _CFDI, "Complemento"), receipt)
    ET.indent(root)
    content: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return content


def _add_payroll(parent: ET.Element, receipt: SyntheticReceipt) -> None:
    payroll = _add(
        parent,
        _NOMINA,
        "Nomina",
        Version="1.2",
        TipoNomina=receipt.payroll_type,
        FechaPago=str(receipt.period_end),
        FechaInicialPago=str(receipt.period_start),
        FechaFinalPago=str(receipt.period_end),
        NumDiasPagados=str((receipt.period_end - receipt.period_start).days + 1),
        TotalPercepciones=_amount(receipt.total_earnings),
        TotalDeducciones=_amount(receipt.total_deductions),
        TotalOtrosPagos=_amount(receipt.total_other_payments),
    )
    _add(
        payroll,
        _NOMINA,
        "Receptor",
        Curp=receipt.employee.curp,
        TipoContrato="01",
        TipoRegimen="02",
        NumEmpleado="1",
        PeriodicidadPago="04" if receipt.payroll_type == "O" else "99",
        ClaveEntFed="CMX",
    )
    if receipt.earnings:
        # Every earning is fully taxed: the corpus does not model exemptions.
        earnings = _add(
            payroll,
            _NOMINA,
            "Percepciones",
            TotalSueldos=_amount(receipt.total_earnings),
            TotalGravado=_amount(receipt.total_earnings),
            TotalExento=_amount(0),
        )
        for entry in receipt.earnings:
            line = _add_line(earnings, "Percepcion", entry)
            _set(line, ImporteGravado=_amount(entry.cents), ImporteExento=_amount(0))
    if receipt.deductions:
        deductions = _add(payroll, _NOMINA, "Deducciones")
        for entry in receipt.deductions:
            _set(_add_line(deductions, "Deduccion", entry), Importe=_amount(entry.cents))
    if receipt.other_payments:
        other_payments = _add(payroll, _NOMINA, "OtrosPagos")
        for entry in receipt.other_payments:
            _set(_add_line(other_payments, "OtroPago", entry), Importe=_amount(entry.cents))


def _add_line(section: ET.Element, tag: str, entry: PayrollEntry) -> ET.Element:
    line = _add(section, _NOMINA, tag, Clave=entry.sat_code, Concepto=entry.concept)
    line.set(f"Tipo{tag}", entry.sat_code)  # TipoPercepcion, TipoDeduccion, TipoOtroPago
    return line


def _add(parent: ET.Element, namespace: str, tag: str, **attributes: str | None) -> ET.Element:
    element = ET.SubElement(parent, f"{{{namespace}}}{tag}")
    _set(element, **attributes)
    return element


def _set(element: ET.Element, **attributes: str | None) -> None:
    """Set the attributes that have a value. None stands for one that the XML omits."""
    for name, value in attributes.items():
        if value is not None:
            element.set(name, value)


def _amount(cents: int | None) -> str | None:
    return None if cents is None else f"{cents // 100}.{cents % 100:02d}"
