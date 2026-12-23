"""CFDI XML: what the corpus writes is what the reader gives back, and bad XML never raises."""

from dataclasses import replace
from datetime import date

import pytest

from app.core.money import Money
from app.core.receipt import (
    LineKind,
    PayrollLine,
    PayrollType,
    ReferenceReceipt,
    ReferenceUnreadable,
)
from app.infrastructure.cfdi_xml_reader import read_cfdi
from eval.corpus.cfdi_writer import write_cfdi
from tests.corpus import RECEIPT

XML = write_cfdi(RECEIPT).decode("utf-8")
PAYROLL = XML[XML.index("<nomina12:Nomina ") : XML.index("</cfdi:Complemento>")]
REFERENCE = ReferenceReceipt(
    employee_name=RECEIPT.employee.name,
    employee_rfc=RECEIPT.employee.rfc,
    employee_curp=RECEIPT.employee.curp,
    employer_name=RECEIPT.employer.name,
    period_start=date(2026, 11, 1),
    period_end=date(2026, 11, 15),
    payroll_type=PayrollType.ORDINARY,
    total_earnings=Money(1_250_000),
    total_deductions=Money(290_000),
    net_pay=Money(1_000_000),
    total_other_payments=Money(40_000),
    lines=(
        PayrollLine(LineKind.EARNING, "SUELDO", Money(1_250_000)),
        PayrollLine(LineKind.DEDUCTION, "ISR", Money(90_000), sat_code="002"),
        PayrollLine(LineKind.DEDUCTION, "PRÉSTAMO", Money(200_000), sat_code="004"),
        PayrollLine(LineKind.OTHER_PAYMENT, "VIÁTICOS", Money(40_000)),
    ),
)


def read_changed(old: str, new: str) -> ReferenceReceipt | ReferenceUnreadable:
    assert old in XML
    return read_cfdi(XML.replace(old, new).encode("utf-8"))


def test_every_value_survives_the_round_trip() -> None:
    assert read_cfdi(write_cfdi(RECEIPT)) == REFERENCE


def test_an_extraordinary_receipt_without_optional_sections_survives_the_round_trip() -> None:
    receipt = replace(RECEIPT, payroll_type="E", deductions=(), other_payments=())

    assert read_cfdi(write_cfdi(receipt)) == replace(
        REFERENCE,
        payroll_type=PayrollType.EXTRAORDINARY,
        total_deductions=None,
        total_other_payments=None,
        net_pay=Money(1_250_000),
        lines=REFERENCE.lines[:1],
    )


def test_an_earning_is_its_taxed_part_plus_its_exempt_part() -> None:
    split = 'ImporteGravado="12000.00" ImporteExento="500.00"'

    assert read_changed('ImporteGravado="12500.00" ImporteExento="0.00"', split) == REFERENCE


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("</cfdi:Comprobante>", ""),
        ("encoding='utf-8'", "encoding='unknown'"),
        ("http://www.sat.gob.mx/cfd/4", "http://www.sat.gob.mx/cfd/3"),
        ('TipoDeComprobante="N"', 'TipoDeComprobante="I"'),
        (PAYROLL, ""),
        (PAYROLL, PAYROLL + PAYROLL),
        (f'Curp="{RECEIPT.employee.curp}"', ""),
        ('Total="10000.00"', 'Total="10.000,00"'),
        ('FechaFinalPago="2026-11-15"', 'FechaFinalPago="2026-11-31"'),
        ('TipoNomina="O"', 'TipoNomina="X"'),
    ],
    ids=[
        "malformed",
        "unknown encoding",
        "another CFDI version",
        "not a payroll CFDI",
        "no payroll complement",
        "two payroll complements",
        "missing CURP",
        "invalid amount",
        "impossible date",
        "unknown payroll type",
    ],
)
def test_an_xml_that_is_not_a_complete_payroll_cfdi_is_unreadable(old: str, new: str) -> None:
    assert read_changed(old, new) == ReferenceUnreadable()


@pytest.mark.parametrize(
    "doctype",
    [
        '<!DOCTYPE x [<!ENTITY a "SUELDO"><!ENTITY b "&a;&a;&a;&a;">]>',
        '<!DOCTYPE x [<!ENTITY b SYSTEM "file:///etc/hostname">]>',
        "<!DOCTYPE x>",
    ],
    ids=["entity expansion", "external entity", "document type only"],
)
def test_a_document_type_declaration_is_refused(doctype: str) -> None:
    assert read_changed("<cfdi:Comprobante", f"{doctype}<cfdi:Comprobante") == ReferenceUnreadable()


@pytest.mark.parametrize("content", [b"", b"%PDF-1.7", b"\xff\xfe\x00"])
def test_a_file_that_is_not_xml_is_unreadable(content: bytes) -> None:
    assert read_cfdi(content) == ReferenceUnreadable()
