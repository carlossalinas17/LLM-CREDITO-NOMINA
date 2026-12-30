"""Turn the result of a use case into what the viewer gets. Nothing is decided or computed here."""

from collections.abc import Iterable
from dataclasses import asdict
from typing import Literal

from app.api.schemas import (
    CalculatedCapacity,
    CatalogResult,
    DecisionResult,
    FieldLabel,
    InputLimits,
    LinesField,
    ModelCall,
    OriginResult,
    ReadLine,
    ReadValue,
    ReasonResult,
    ReceiptResult,
    SampleItem,
    ValueField,
    WithheldCapacity,
)
from app.core.analyze_receipt import ReceiptAnalysis
from app.core.capacity import CapacityCalculated, CapacityWithheld
from app.core.receipt import FieldName, LineKind, RawExtraction, RawField, Receipt
from app.core.review import Finding
from app.labels import (
    FIELD_LABELS,
    MODE_LABELS,
    ORIGIN_LABELS,
    REVIEW_REASON_LABELS,
    SAMPLE_LABELS,
    WITHHELD_REASON_LABELS,
)
from app.settings import (
    DEMO_SAMPLES,
    MAX_PDF_BYTES,
    MAX_PDF_PAGES,
    MAX_QUESTION_CHARS,
    MAX_XML_BYTES,
    Mode,
    Origin,
)

_NOT_READ = RawField(value=None, evidence=None)
_LINE_KINDS = {kind.field: kind for kind in LineKind}


def present_catalog(mode: Mode) -> CatalogResult:
    local = mode is not Mode.PUBLIC
    return CatalogResult(
        mode=mode,
        mode_label=MODE_LABELS[mode],
        upload=local,
        free_text=local,
        limits=InputLimits(
            pdf_bytes=MAX_PDF_BYTES,
            pdf_pages=MAX_PDF_PAGES,
            xml_bytes=MAX_XML_BYTES,
            question_chars=MAX_QUESTION_CHARS,
        ),
        samples=tuple(
            SampleItem(id=sample, label=SAMPLE_LABELS[sample]) for sample in DEMO_SAMPLES
        ),
    )


def present_receipt(analysis: ReceiptAnalysis, answered_by: Origin) -> ReceiptResult:
    """`answered_by` says where the reply came from, if the document got as far as the model."""
    findings = analysis.outcome.findings
    meta = analysis.extraction.meta if analysis.extraction else None
    origin = answered_by if meta else Origin.NOT_CALLED
    return ReceiptResult(
        origin=OriginResult(code=origin, label=ORIGIN_LABELS[origin]),
        document_id=analysis.document_id,
        status=analysis.outcome.status,
        receipt_reasons=_reasons(finding for finding in findings if finding.field is None),
        fields=tuple(_field(analysis, name) for name in FieldName),
        capacity=_capacity(analysis.capacity),
        model=ModelCall(**asdict(meta)) if meta else None,
    )


def _field(analysis: ReceiptAnalysis, name: FieldName) -> ValueField | LinesField:
    label, decision = FIELD_LABELS[name], _decision(analysis, name)
    extraction = analysis.extraction if isinstance(analysis.extraction, RawExtraction) else None
    kind = _LINE_KINDS.get(name)
    if kind is None:
        printed = extraction.header.get(name, _NOT_READ) if extraction else _NOT_READ
        read = ReadValue(value=printed.value, evidence=printed.evidence)
        return ValueField(name=name, label=label, read=read, decision=decision)
    lines = tuple(
        ReadLine(
            sat_code=line.sat_code,
            concept=line.concept,
            amount=line.amount,
            evidence=line.evidence,
        )
        for line in (extraction.lines if extraction else ())
        if line.kind is kind
    )
    return LinesField(name=name, label=label, lines=lines, decision=decision)


def _decision(analysis: ReceiptAnalysis, name: FieldName) -> DecisionResult:
    if analysis.outcome.in_review(name):
        covering = (finding for finding in analysis.outcome.findings if finding.covers(name))
        return DecisionResult(status="in_review", reasons=_reasons(covering))
    status: Literal["accepted", "absent"] = (
        "accepted" if _is_printed(analysis.receipt, name) else "absent"
    )
    return DecisionResult(status=status, reasons=())


def _is_printed(receipt: Receipt, name: FieldName) -> bool:
    kind = _LINE_KINDS.get(name)
    if kind is not None:
        return bool(receipt.lines_of(kind))
    return any(field.name is name and not field.is_absent for field in receipt.header)


def _reasons(findings: Iterable[Finding]) -> tuple[ReasonResult, ...]:
    """Name each reason once, although several lines of a field can share it."""
    return tuple(
        ReasonResult(code=reason, message=REVIEW_REASON_LABELS[reason])
        for reason in dict.fromkeys(finding.reason for finding in findings)
    )


def _capacity(
    capacity: CapacityCalculated | CapacityWithheld,
) -> CalculatedCapacity | WithheldCapacity:
    if isinstance(capacity, CapacityCalculated):
        return CalculatedCapacity(
            amount_cents=capacity.amount.cents,
            loans_cents=capacity.loans.cents,
            cap_basis_points=capacity.cap_basis_points,
        )
    return WithheldCapacity(
        reasons=tuple(
            ReasonResult(code=reason, message=WITHHELD_REASON_LABELS[reason])
            for reason in capacity.reasons
        ),
        fields=tuple(FieldLabel(name=name, label=FIELD_LABELS[name]) for name in capacity.fields),
    )
