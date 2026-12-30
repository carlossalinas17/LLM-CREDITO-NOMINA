"""Keep the recordings of paid calls in a JSON Lines file, whatever was asked in them."""

import json
from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.infrastructure.atomic_file import replace_text


class CallRecording(BaseModel, ABC):
    """One call: how it was made and what it cost. A subclass adds what came back."""

    # A damaged recording must not repeat its values in the error.
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    prompt_version: str
    prompt_sha256: str
    model_id: str
    region: str
    recorded_at: AwareDatetime
    input_tokens: int
    output_tokens: int
    latency_ms: int

    @property
    @abstractmethod
    def key(self) -> tuple[str, str, str]:
        """The hash of what was asked, the prompt version and the model."""


class JsonlStore[R: CallRecording]:
    """A JSON Lines file with one recording per key."""

    def __init__(self, path: Path, model: type[R]) -> None:
        """Validate every line. One that cannot be parsed refuses the whole file."""
        self._path = path
        # Not splitlines(): it also splits at separators that JSON leaves inside a value.
        lines = path.read_text(encoding="utf-8").split("\n") if path.exists() else []
        recordings = [model.model_validate_json(line) for line in lines if line]
        self._recordings = {recording.key: recording for recording in recordings}

    @property
    def keys(self) -> frozenset[tuple[str, str, str]]:
        return frozenset(self._recordings)

    def find(self, subject_sha256: str, prompt_version: str, model_id: str) -> R | None:
        return self._recordings.get((subject_sha256, prompt_version, model_id))

    def save(self, recording: R) -> None:
        """Write the file after every call, so a run that stops keeps what it paid for."""
        self._recordings[recording.key] = recording
        lines = [
            json.dumps(kept.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
            for _, kept in sorted(self._recordings.items())
        ]
        replace_text(self._path, "\n".join(lines) + "\n")
