"""CFDI writer: where each value goes, and nothing that could pass as a real document."""

import xml.etree.ElementTree as ET
from dataclasses import replace

from eval.corpus.cfdi_writer import write_cfdi
from eval.corpus.records import TAX_REFUND, PayrollEntry, SyntheticReceipt
from tests.corpus import RECEIPT, receipt_from_seed

CFDI = "{http://www.sat.gob.mx/cfd/4}"
NOMINA = "{http://www.sat.gob.mx/nomina12}"


def written(receipt: SyntheticReceipt) -> tuple[ET.Element, ET.Element]:
    """The CFDI node and its payroll complement."""
    root = ET.fromstring(write_cfdi(receipt))
    (payroll,) = root.findall(f"{CFDI}Complemento/{NOMINA}Nomina")
    return root, payroll


def attributes(parent: ET.Element, path: str, *names: str) -> list[tuple[str | None, ...]]:
    return [tuple(node.get(name) for name in names) for node in parent.findall(path)]


def test_the_cfdi_holds_the_name_the_rfc_the_employer_and_the_net_pay() -> None:
    root, _ = written(RECEIPT)

    assert root.tag == f"{CFDI}Comprobante"
    assert root.get("Version") == "4.0"
    assert root.get("TipoDeComprobante") == "N"
    assert attributes(root, ".", "SubTotal", "Descuento", "Total") == [
        ("12900.00", "2900.00", "10000.00")
    ]
    assert attributes(root, f"{CFDI}Receptor", "Nombre", "Rfc") == [
        (RECEIPT.employee.name, RECEIPT.employee.rfc)
    ]
    assert attributes(root, f"{CFDI}Emisor", "Nombre", "Rfc") == [
        (RECEIPT.employer.name, RECEIPT.employer.rfc)
    ]


def test_the_complement_holds_the_remaining_fields() -> None:
    _, payroll = written(RECEIPT)

    assert attributes(payroll, f"{NOMINA}Receptor", "Curp") == [(RECEIPT.employee.curp,)]
    assert attributes(
        payroll, ".", "TipoNomina", "FechaInicialPago", "FechaFinalPago", "NumDiasPagados"
    ) == [("O", "2026-11-01", "2026-11-15", "15")]
    assert attributes(payroll, ".", "TotalPercepciones", "TotalDeducciones", "TotalOtrosPagos") == [
        ("12500.00", "2900.00", "400.00")
    ]
    assert attributes(
        payroll,
        f"{NOMINA}Percepciones/{NOMINA}Percepcion",
        *("TipoPercepcion", "Concepto", "ImporteGravado", "ImporteExento"),
    ) == [("001", "SUELDO", "12500.00", "0.00")]
    assert attributes(
        payroll,
        f"{NOMINA}Deducciones/{NOMINA}Deduccion",
        *("TipoDeduccion", "Concepto", "Importe"),
    ) == [("002", "ISR", "900.00"), ("004", "PRÉSTAMO", "2000.00")]
    assert attributes(
        payroll, f"{NOMINA}OtrosPagos/{NOMINA}OtroPago", "TipoOtroPago", "Concepto", "Importe"
    ) == [("003", "VIÁTICOS", "400.00")]


def test_the_total_of_a_section_that_does_not_exist_is_omitted() -> None:
    root, payroll = written(replace(RECEIPT, deductions=(), other_payments=()))

    assert attributes(root, ".", "SubTotal", "Descuento", "Total") == [
        ("12500.00", None, "12500.00")
    ]
    assert attributes(payroll, ".", "TotalPercepciones", "TotalDeducciones", "TotalOtrosPagos") == [
        ("12500.00", None, None)
    ]
    assert payroll.find(f"{NOMINA}Deducciones") is None
    assert payroll.find(f"{NOMINA}OtrosPagos") is None


def test_a_receipt_without_earnings_adds_up_its_other_payments() -> None:
    refund = PayrollEntry(TAX_REFUND, "REINTEGRO DE ISR", 5)
    root, payroll = written(
        replace(RECEIPT, earnings=(), deductions=(), other_payments=(refund, refund))
    )

    assert root.get("Total") == payroll.get("TotalOtrosPagos") == "0.10"
    assert attributes(payroll, f"{NOMINA}OtrosPagos/{NOMINA}OtroPago", "TipoOtroPago") == [
        ("001",),
        ("001",),
    ]
    assert payroll.get("TotalPercepciones") is None
    assert payroll.find(f"{NOMINA}Percepciones") is None


def test_an_extraordinary_payroll_has_no_regular_frequency() -> None:
    path = f"{NOMINA}Receptor"
    _, ordinary = written(RECEIPT)
    _, extraordinary = written(replace(RECEIPT, payroll_type="E"))

    assert extraordinary.get("TipoNomina") == "E"
    assert attributes(ordinary, path, "PeriodicidadPago") == [("04",)]
    assert attributes(extraordinary, path, "PeriodicidadPago") == [("99",)]


def test_the_document_is_marked_synthetic_and_is_not_signed() -> None:
    content = write_cfdi(RECEIPT).decode("utf-8")
    root, _ = written(RECEIPT)

    assert "<!--SYNTHETIC TEST DATA: unsigned, not a tax document-->" in content
    assert root.get("Serie") == "SINTETICO"
    assert not {"Sello", "Certificado", "NoCertificado", "Folio"} & set(root.attrib)
    assert "TimbreFiscalDigital" not in content
    assert "UUID" not in content


def test_the_xml_depends_only_on_the_seed() -> None:
    assert write_cfdi(receipt_from_seed(7)) == write_cfdi(receipt_from_seed(7))
    assert write_cfdi(receipt_from_seed(7)) != write_cfdi(receipt_from_seed(8))
