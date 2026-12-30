"""Recordings: what is kept from a call, and when it may stand in for a new one."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import FieldName, RawExtraction
from app.infrastructure import extraction_schema
from app.infrastructure.extraction_schema import PROMPT_VERSION, prompt_sha256
from app.infrastructure.replay_extractor import (
    RecordingExtractor,
    RecordingMissing,
    RecordingStore,
    ReplayExtractor,
)
from tests.fakes import FakeExtractor
from tests.receipts import CLEAN_EXTRACTION, SOURCE_TEXT, printing

DOCUMENT = DocumentText(SOURCE_TEXT)
META = replace(CLEAN_EXTRACTION.meta, model_id="profile-a", prompt_version=PROMPT_VERSION)
ACCEPTED = replace(CLEAN_EXTRACTION, meta=META)
NOW = datetime(2026, 12, 22, 18, 30, tzinfo=UTC)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "recordings" / "extraction.jsonl"


def record(
    path: Path, result: RawExtraction | ExtractionRejected, document: DocumentText = DOCUMENT
) -> RawExtraction | ExtractionRejected:
    store = RecordingStore(path)
    recorder = RecordingExtractor(FakeExtractor(result), store, region="us-east-1", now=lambda: NOW)
    return recorder.extract(document)


def replay(
    path: Path, document: DocumentText = DOCUMENT, model_id: str = "profile-a"
) -> RawExtraction | ExtractionRejected:
    return ReplayExtractor(RecordingStore(path), model_id).extract(document)


@pytest.mark.parametrize(
    "result",
    [ACCEPTED, *(ExtractionRejected(code, META) for code in RejectionCode)],
    ids=["accepted", *RejectionCode],
)
def test_a_result_is_returned_recorded_and_replayed_unchanged(
    result: RawExtraction | ExtractionRejected, path: Path
) -> None:
    assert record(path, result) == result

    assert replay(path) == result


def test_a_recording_keeps_the_response_and_everything_about_the_call(path: Path) -> None:
    record(path, ACCEPTED)

    (line,) = path.read_text(encoding="utf-8").splitlines()
    kept = json.loads(line)
    extraction = kept.pop("extraction")
    assert extraction["header"]["net_pay"] == {
        "value": "10,000.00",
        "evidence": "NETO A PAGAR 10,000.00",
    }
    assert len(extraction["lines"]) == 4
    assert kept == {
        "document_sha256": DOCUMENT.sha256,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": prompt_sha256(),
        "model_id": "profile-a",
        "region": "us-east-1",
        "recorded_at": "2026-12-22T18:30:00Z",
        "input_tokens": 900,
        "output_tokens": 300,
        "latency_ms": 1_200,
        "outcome": "ok",
        "rejection_code": None,
    }
    assert list(kept) == sorted(kept)


def test_a_rejection_is_recorded_without_any_value(path: Path) -> None:
    record(path, ExtractionRejected(RejectionCode.EXTRA_FIELD, META))

    kept = json.loads(path.read_text(encoding="utf-8"))
    assert (kept["outcome"], kept["rejection_code"]) == ("rejected", "extra_field")
    assert kept["extraction"] is None


@pytest.mark.parametrize(
    ("part", "changed"),
    [("SYSTEM_PROMPT", "another prompt"), ("EXTRACTION_SCHEMA", {"type": "object"})],
)
def test_a_changed_prompt_or_schema_needs_a_new_recording(
    part: str, changed: object, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record(path, ACCEPTED)
    monkeypatch.setattr(extraction_schema, part, changed)

    with pytest.raises(RecordingMissing, match="a new recording is needed"):
        replay(path)


def test_another_prompt_version_model_or_text_needs_a_new_recording(path: Path) -> None:
    record(path, replace(ACCEPTED, meta=replace(META, prompt_version="earlier")))
    with pytest.raises(RecordingMissing):
        replay(path)

    record(path, ACCEPTED)
    with pytest.raises(RecordingMissing):
        replay(path, model_id="profile-b")
    with pytest.raises(RecordingMissing):
        replay(path, DocumentText(f"{SOURCE_TEXT} "))
    assert replay(path) == ACCEPTED


def test_without_recordings_the_error_names_only_the_document(path: Path) -> None:
    with pytest.raises(RecordingMissing) as missing:
        replay(path)

    assert str(missing.value) == f"document {DOCUMENT.sha256}: a new recording is needed"


def test_a_later_run_keeps_the_earlier_recordings_and_replaces_its_own(path: Path) -> None:
    other = DocumentText("another receipt")
    corrected = replace(printing(FieldName.NET_PAY, "9,999.99"), meta=META)

    record(path, ACCEPTED)
    record(path, ACCEPTED, other)
    record(path, corrected)

    assert (replay(path), replay(path, other)) == (corrected, ACCEPTED)
    hashes = [json.loads(line)["document_sha256"] for line in path.read_text("utf-8").splitlines()]
    assert hashes == sorted([DOCUMENT.sha256, other.sha256])


def test_a_line_separator_inside_a_value_does_not_split_the_recording(path: Path) -> None:
    unusual = replace(printing(FieldName.EMPLOYEE_NAME, "XANDREL\u2028ZUVANDRI\x85\r\n"), meta=META)

    record(path, unusual)

    assert replay(path) == unusual


@pytest.mark.parametrize(
    "damage",
    [
        {"outcome": "rejected"},
        {"extraction": None},
        {"rejection_code": "malformed"},
        {"input_tokens": "10,000.00"},
    ],
    ids=["outcome", "no extraction", "both results", "tokens"],
)
def test_a_damaged_recording_is_refused_without_showing_its_values(
    damage: dict[str, object], path: Path
) -> None:
    record(path, ACCEPTED)
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | damage), encoding="utf-8")

    with pytest.raises(ValidationError) as refused:
        RecordingStore(path)

    assert "10,000.00" not in str(refused.value)
    assert "ZUQX850230AB4" not in str(refused.value)
