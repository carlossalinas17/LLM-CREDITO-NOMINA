"""The validation rules that every receipt goes through."""

from app.core.validation.evidence_rule import EvidenceRule
from app.core.validation.extraordinary_rule import ExtraordinaryPayrollRule
from app.core.validation.identifier_rules import CurpRule, RfcRule
from app.core.validation.line_totals_rule import LineTotalsRule
from app.core.validation.net_pay_rule import NetPayRule
from app.core.validation.period_rule import PeriodRule
from app.core.validation.reference_rule import ReferenceRule
from app.core.validation.rule import ValidationRule


def default_rules() -> list[ValidationRule]:
    """Every rule, in the order its findings are reported."""
    return [
        EvidenceRule(),
        RfcRule(),
        CurpRule(),
        NetPayRule(),
        LineTotalsRule(),
        PeriodRule(),
        ExtraordinaryPayrollRule(),
        ReferenceRule(),
    ]
