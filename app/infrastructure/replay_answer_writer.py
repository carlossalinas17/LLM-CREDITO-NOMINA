"""Record the result of a paid answer once, and replay it without the provider.

What is recorded is the result of the port, before any check: the core checks it again on every
replay. A recording belongs to the exact message that was sent, so it does not matter how its
passages were found.
"""

import hashlib
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.core.policy_answer import AnswerDraft, DraftCitation
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, AnswerWriter, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.answer_schema import (
    ANSWER_PROMPT_VERSION,
    answer_prompt_sha256,
    user_message,
)
from app.infrastructure.jsonl_store import CallRecording, JsonlStore
from app.infrastructure.replay_extractor import RecordingMissing


def message_sha256(question: str, passages: Sequence[Passage]) -> str:
    # "surrogatepass": text that is not valid Unicode still gets a hash instead of an error.
    message = user_message(question, passages).encode("utf-8", "surrogatepass")
    return hashlib.sha256(message).hexdigest()


class RecordedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    answer: str | None
    citations: tuple[DraftCitation, ...]


class AnswerRecording(CallRecording):
    """One answer: the message that was sent and the result. A null answer is a result too."""

    message_sha256: str
    outcome: Literal["ok", "rejected"]
    answer: RecordedAnswer | None
    rejection_code: RejectionCode | None

    @model_validator(mode="after")
    def _has_the_result_of_its_outcome(self) -> Self:
        present = (self.answer is not None, self.rejection_code is not None)
        if present != (self.outcome == "ok", self.outcome == "rejected"):
            raise ValueError("the result does not match the outcome")
        return self

    @property
    def key(self) -> tuple[str, str, str]:
        return self.message_sha256, self.prompt_version, self.model_id

    def result(self) -> AnswerDraft | AnswerRejected:
        meta = ExtractionMeta(
            self.model_id,
            self.prompt_version,
            self.input_tokens,
            self.output_tokens,
            self.latency_ms,
        )
        if self.rejection_code is not None:
            return AnswerRejected(self.rejection_code, meta)
        assert self.answer is not None  # checked when the recording was built
        return AnswerDraft(self.answer.answer, self.answer.citations, meta)


class AnswerRecordingStore(JsonlStore[AnswerRecording]):
    """One recording per message, prompt version and model."""

    def __init__(self, path: Path) -> None:
        super().__init__(path, AnswerRecording)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RecordingAnswerWriter:
    """Passes each call to another writer and records its result, rejections included."""

    def __init__(
        self,
        writer: AnswerWriter,
        store: AnswerRecordingStore,
        region: str,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._writer = writer
        self._store = store
        self._region = region
        self._now = now

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft | AnswerRejected:
        result = self._writer.write(question, passages)
        answer, code = None, None
        if isinstance(result, AnswerRejected):
            code = result.code
        else:
            answer = RecordedAnswer(answer=result.answer, citations=result.citations)
        self._store.save(
            AnswerRecording(
                message_sha256=message_sha256(question, passages),
                prompt_version=result.meta.prompt_version,
                prompt_sha256=answer_prompt_sha256(),
                model_id=result.meta.model_id,
                region=self._region,
                recorded_at=self._now(),
                input_tokens=result.meta.input_tokens,
                output_tokens=result.meta.output_tokens,
                latency_ms=result.meta.latency_ms,
                outcome="ok" if code is None else "rejected",
                answer=answer,
                rejection_code=code,
            )
        )
        return result


class ReplayAnswerWriter:
    """Answers from the recordings only. It holds no provider, so it cannot make a call."""

    def __init__(self, store: AnswerRecordingStore, model_id: str) -> None:
        self._store = store
        self._model_id = model_id

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft | AnswerRejected:
        sha256 = message_sha256(question, passages)
        recording = self._store.find(sha256, ANSWER_PROMPT_VERSION, self._model_id)
        # The hash also catches a prompt that was edited without a new version.
        if recording is None or recording.prompt_sha256 != answer_prompt_sha256():
            raise RecordingMissing(sha256)
        return recording.result()
