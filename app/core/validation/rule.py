"""The contract every validation rule follows."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.document import DocumentText
from app.core.receipt import Receipt
from app.core.review import Finding


@dataclass(frozen=True, slots=True)
class RuleContext:
    """Everything a rule may look at."""

    receipt: Receipt
    document: DocumentText


class ValidationRule(Protocol):
    """One reason to distrust a receipt. A rule reports findings and changes nothing."""

    def check(self, ctx: RuleContext) -> Sequence[Finding]: ...
