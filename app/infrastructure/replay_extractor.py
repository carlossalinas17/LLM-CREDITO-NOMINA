"""Record the result of a paid extraction once, and replay it without the provider.

What is recorded is the result of the port, not the response of one provider, so any
FieldExtractor can be recorded.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, FieldExtractor, RejectionCode
from app.core.receipt import ExtractionMeta, FieldName, RawExtraction, RawField, RawLine
from app.infrastructure.extraction_schema import PROMPT_VERSION, prompt_sha256
from app.infrastructure.jsonl_store import CallRecording, JsonlStore


class RecordingMissing(Exception):
    """No recording is valid for this document, model and prompt."""

    def __init__(self, document_sha256: str) -> None:
        super().__init__(f"document {document_sha256}: a new recording is needed")


class RecordedExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    header: dict[FieldName, RawField]
    lines: tuple[RawLine, ...]


class Recording(CallRecording):
    """One extraction: the document that was asked about and the result."""

    document_sha256: str
    outcome: Literal["ok", "rejected"]
    extraction: RecordedExtraction | None
    rejection_code: RejectionCode | None

    @model_validator(mode="after")
    def _has_the_result_of_its_outcome(self) -> Self:
        present = (self.extraction is not None, self.rejection_code is not None)
        if present != (self.outcome == "ok", self.outcome == "rejected"):
            raise ValueError("the result does not match the outcome")
        return self

    @property
    def key(self) -> tuple[str, str, str]:
        return self.document_sha256, self.prompt_version, self.model_id

    def result(self) -> RawExtraction | ExtractionRejected:
        meta = ExtractionMeta(
            self.model_id,
            self.prompt_version,
            self.input_tokens,
            self.output_tokens,
            self.latency_ms,
        )
        if self.rejection_code is not None:
            return ExtractionRejected(self.rejection_code, meta)
        assert self.extraction is not None  # checked when the recording was built
        return RawExtraction(self.extraction.header, self.extraction.lines, meta)


class RecordingStore(JsonlStore[Recording]):
    """One recording per document, prompt version and model."""

    def __init__(self, path: Path) -> None:
        super().__init__(path, Recording)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RecordingExtractor:
    """Passes each call to another extractor and records its result, rejections included."""

    def __init__(
        self,
        extractor: FieldExtractor,
        store: RecordingStore,
        region: str,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._extractor = extractor
        self._store = store
        self._region = region
        self._now = now

    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected:
        result = self._extractor.extract(document)
        extraction, code = None, None
        if isinstance(result, ExtractionRejected):
            code = result.code
        else:
            extraction = RecordedExtraction(header=dict(result.header), lines=result.lines)
        self._store.save(
            Recording(
                document_sha256=document.sha256,
                prompt_version=result.meta.prompt_version,
                prompt_sha256=prompt_sha256(),
                model_id=result.meta.model_id,
                region=self._region,
                recorded_at=self._now(),
                input_tokens=result.meta.input_tokens,
                output_tokens=result.meta.output_tokens,
                latency_ms=result.meta.latency_ms,
                outcome="ok" if code is None else "rejected",
                extraction=extraction,
                rejection_code=code,
            )
        )
        return result


class ReplayExtractor:
    """Answers from the recordings only. It holds no provider, so it cannot make a call."""

    def __init__(self, store: RecordingStore, model_id: str) -> None:
        self._store = store
        self._model_id = model_id

    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected:
        recording = self._store.find(document.sha256, PROMPT_VERSION, self._model_id)
        # The hash also catches a prompt that was edited without a new version.
        if recording is None or recording.prompt_sha256 != prompt_sha256():
            raise RecordingMissing(document.sha256)
        return recording.result()
