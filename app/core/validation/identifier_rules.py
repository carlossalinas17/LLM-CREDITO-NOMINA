"""Identifier rules: a bad RFC or CURP sends its field to review and never rejects the receipt.

An absent identifier is left to the evidence rule. One that was printed but has no
value fails the format.
"""

from collections.abc import Sequence

from app.core.identifiers import IdentifierProblem, curp_problem, rfc_problem
from app.core.review import Finding
from app.core.validation.rule import RuleContext

_RFC_RULE = "rfc"
_CURP_RULE = "curp"

_PERSON_RFC_LENGTH = 13


class RfcRule:
    """Checks the pattern and the check digit of the employee RFC."""

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        field = ctx.receipt.employee_rfc
        problem = None if field.is_absent else _person_rfc_problem(field.value or "")
        return () if problem is None else (Finding(field.name, problem, _RFC_RULE),)


class CurpRule:
    """Checks the pattern of the CURP. No check digit is verified."""

    def check(self, ctx: RuleContext) -> Sequence[Finding]:
        field = ctx.receipt.employee_curp
        problem = None if field.is_absent else curp_problem(field.value or "")
        return () if problem is None else (Finding(field.name, problem, _CURP_RULE),)


def _person_rfc_problem(rfc: str) -> IdentifierProblem | None:
    # The SAT pattern also accepts the 12 characters of a company, never an employee.
    if len(rfc) != _PERSON_RFC_LENGTH:
        return IdentifierProblem.RFC_FORMAT
    return rfc_problem(rfc)
