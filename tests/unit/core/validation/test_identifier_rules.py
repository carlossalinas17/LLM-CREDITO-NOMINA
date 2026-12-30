"""Identifier rules: a bad RFC or CURP sends its own field to review and nothing else."""

from dataclasses import replace

import pytest

from app.core.identifiers import IdentifierProblem
from app.core.receipt import ExtractedField, FieldName
from app.core.review import Finding
from app.core.validation.identifier_rules import CurpRule, RfcRule
from tests.receipts import CLEAN_RECEIPT, findings_of


@pytest.mark.parametrize("rule", [RfcRule(), CurpRule()])
def test_valid_identifiers_with_an_impossible_date_pass(rule: RfcRule | CurpRule) -> None:
    assert findings_of(rule, CLEAN_RECEIPT) == []


@pytest.mark.parametrize(
    ("rfc", "problem"),
    [
        ("ZUQX850230AB5", IdentifierProblem.RFC_CHECK_DIGIT),
        ("ZUQX851330AB4", IdentifierProblem.RFC_FORMAT),
        ("ZQX850230AB8", IdentifierProblem.RFC_FORMAT),  # valid, but the company form
        (None, IdentifierProblem.RFC_FORMAT),  # printed, but not read as an identifier
    ],
)
def test_a_bad_employee_rfc_goes_to_review(rfc: str | None, problem: IdentifierProblem) -> None:
    receipt = replace(CLEAN_RECEIPT, employee_rfc=replace(CLEAN_RECEIPT.employee_rfc, value=rfc))

    assert findings_of(RfcRule(), receipt) == [Finding(FieldName.EMPLOYEE_RFC, problem, "rfc")]


@pytest.mark.parametrize("curp", ["ZUQX851330HDFRRL07", None])
def test_a_bad_curp_goes_to_review(curp: str | None) -> None:
    receipt = replace(CLEAN_RECEIPT, employee_curp=replace(CLEAN_RECEIPT.employee_curp, value=curp))

    assert findings_of(CurpRule(), receipt) == [
        Finding(FieldName.EMPLOYEE_CURP, IdentifierProblem.CURP_FORMAT, "curp")
    ]


def test_an_absent_identifier_is_left_to_the_evidence_rule() -> None:
    receipt = replace(
        CLEAN_RECEIPT,
        employee_rfc=ExtractedField(FieldName.EMPLOYEE_RFC),
        employee_curp=ExtractedField(FieldName.EMPLOYEE_CURP),
    )

    assert findings_of(RfcRule(), receipt) == []
    assert findings_of(CurpRule(), receipt) == []
