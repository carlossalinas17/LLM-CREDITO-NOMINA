"""The store shared by every kind of recording, and the committed file it must not change."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.infrastructure.jsonl_store import CallRecording, JsonlStore
from app.infrastructure.replay_extractor import Recording, RecordingStore
from eval.corpus.build import DATA_DIR


class Reply(CallRecording):
    """A second kind of recording, to prove that the store knows nothing about receipts."""

    message_sha256: str
    text: str

    @property
    def key(self) -> tuple[str, str, str]:
        return self.message_sha256, self.prompt_version, self.model_id


def reply(message: str, text: str, prompt_version: str = "v1", model_id: str = "model-a") -> Reply:
    return Reply(
        message_sha256=message,
        text=text,
        prompt_version=prompt_version,
        prompt_sha256="hash of the prompt",
        model_id=model_id,
        region="global",
        recorded_at=datetime(2026, 12, 29, 18, 30, tzinfo=UTC),
        input_tokens=900,
        output_tokens=300,
        latency_ms=1_200,
    )


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "recordings" / "calls.jsonl"


@pytest.fixture
def committed() -> bytes:
    # As Git stores it. A checkout on Windows may add a carriage return to each line, and a
    # recording never has one: JSON escapes it inside a value.
    content = (DATA_DIR / "recordings" / "extraction.jsonl").read_bytes()
    return content.replace(b"\r\n", b"\n")


@pytest.mark.parametrize(
    "open_store",
    [RecordingStore, lambda path: JsonlStore(path, Recording)],
    ids=["receipt store", "generic store"],
)
def test_the_committed_receipt_recordings_are_saved_as_the_same_bytes(
    open_store: Callable[[Path], JsonlStore[Recording]], committed: bytes, path: Path
) -> None:
    path.parent.mkdir()
    path.write_bytes(committed)
    store = open_store(path)
    assert len(store.keys) == committed.count(b"\n") > 0
    recording = store.find(*min(store.keys))
    assert recording is not None

    path.unlink()  # so that the file compared below is the one that the store writes
    store.save(recording)

    assert path.read_bytes() == committed


def test_one_damaged_line_refuses_the_whole_file_without_its_values(
    committed: bytes, path: Path
) -> None:
    first, others = committed.decode("utf-8").split("\n", 1)
    damaged = json.loads(first) | {"input_tokens": "ZUQX850230AB4"}
    path.parent.mkdir()
    path.write_text(f"{others}{json.dumps(damaged)}\n", encoding="utf-8")

    with pytest.raises(ValidationError) as refused:
        JsonlStore(path, Recording)

    assert "input_tokens" in str(refused.value)
    assert "ZUQX850230AB4" not in str(refused.value)
    assert damaged["document_sha256"] not in str(refused.value)


def test_another_kind_of_recording_is_kept_with_everything_about_its_call(path: Path) -> None:
    kept = reply("b", "Hasta 40%\u2028del pago")  # a separator that must not split the line
    JsonlStore(path, Reply).save(kept)

    assert JsonlStore(path, Reply).find("b", "v1", "model-a") == kept
    (line,) = path.read_text(encoding="utf-8").removesuffix("\n").split("\n")
    assert json.loads(line) == {
        "message_sha256": "b",
        "text": "Hasta 40%\u2028del pago",
        "prompt_version": "v1",
        "prompt_sha256": "hash of the prompt",
        "model_id": "model-a",
        "region": "global",
        "recorded_at": "2026-12-29T18:30:00Z",
        "input_tokens": 900,
        "output_tokens": 300,
        "latency_ms": 1_200,
    }


def test_a_damaged_line_of_another_kind_does_not_show_its_values_either(path: Path) -> None:
    JsonlStore(path, Reply).save(reply("a", "ok"))
    damaged = json.loads(path.read_text(encoding="utf-8")) | {"approved": "ZUQX850230AB4"}
    path.write_text(json.dumps(damaged), encoding="utf-8")

    with pytest.raises(ValidationError) as refused:
        JsonlStore(path, Reply)

    assert "approved" in str(refused.value)
    assert "ZUQX850230AB4" not in str(refused.value)


@pytest.mark.parametrize(
    "key",
    [("b", "v1", "model-a"), ("a", "v2", "model-a"), ("a", "v1", "model-b")],
    ids=["subject", "prompt version", "model"],
)
def test_a_recording_is_found_only_by_its_complete_key(
    key: tuple[str, str, str], path: Path
) -> None:
    store = JsonlStore(path, Reply)
    store.save(reply("a", "ok"))

    assert store.find(*key) is None
    assert store.keys == {("a", "v1", "model-a")}


def test_saving_replaces_only_the_recording_with_the_same_key(path: Path) -> None:
    store = JsonlStore(path, Reply)
    others = [reply("b", "b"), reply("a", "v2", "v2"), reply("a", "model-b", model_id="model-b")]
    for recording in [*others, reply("a", "first"), reply("a", "second")]:
        store.save(recording)

    reopened = JsonlStore(path, Reply)
    assert reopened.keys == {recording.key for recording in others} | {("a", "v1", "model-a")}
    assert reopened.find("a", "v1", "model-a") == reply("a", "second")
    assert [reopened.find(*recording.key) for recording in others] == others
    # In the order of the keys, so the file does not depend on the order of the calls.
    texts = [json.loads(line)["text"] for line in path.read_text(encoding="utf-8").splitlines()]
    assert texts == ["second", "model-b", "v2", "b"]
