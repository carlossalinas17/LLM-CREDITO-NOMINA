"""The contract every validation rule follows."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.document import DocumentText
from app.core.receipt import Receipt, ReferenceReceipt
from app.core.review import Finding


@dataclass(frozen=True, slots=True)
class RuleContext:
    """Everything a rule may look at. `reference` is None when no usable XML was supplied."""

    receipt: Receipt
    document: DocumentText
    reference: ReferenceReceipt | None = None


class ValidationRule(Protocol):
    """One reason to distrust a receipt. A rule reports findings and changes nothing."""

    def check(self, ctx: RuleContext) -> Sequence[Finding]: ...
