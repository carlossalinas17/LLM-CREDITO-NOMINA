"""The results table: what it says, where it goes and when it must not be published."""

import json
import shutil
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.core.receipt import FieldName
from eval.__main__ import main
from eval.corpus.build import DATA_DIR
from eval.metrics import Cost, FieldMetrics, Latency, Metrics, Share
from eval.table import ResultsNotPublished, RunLabels, render_table, replace_table

LABELS = RunLabels(
    receipts=10,
    seed=7,
    layouts=("A",),
    has_scans=False,
    model_id="some-model",
    prompt_version="extraction-v9",
    first_recorded=date(2026, 12, 30),
    last_recorded=date(2026, 12, 30),
)
RFC = FieldMetrics(Share(7, 10), in_review=Share(2, 10), wrong_accepted=Share(1, 10))
EMPTY = FieldMetrics(Share(0, 0), Share(0, 0), Share(0, 0))
METRICS = Metrics(
    fields={name: RFC if name is FieldName.EMPLOYEE_RFC else EMPTY for name in FieldName},
    receipts_in_review=Share(1, 8),
    tampered_detected=Share(3, 4),
    cost=Cost(Decimal("0.0045"), calls=2),
    latency=Latency(p50_ms=950, p95_ms=3528),
)
TABLE = render_table(LABELS, METRICS)
README = "# Título\n\n<!-- results:start -->\nold\n<!-- results:end -->\n\nFin\n"


def test_each_field_has_its_three_shares() -> None:
    assert "| RFC del empleado | 10 | 70.0% | 20.0% | 10.0% |" in TABLE.splitlines()


def test_a_field_without_values_has_no_percentage() -> None:
    assert "| CURP del empleado | 0 | n/d | n/d | n/d |" in TABLE.splitlines()


def test_every_field_has_a_row() -> None:
    rows = [line for line in TABLE.splitlines() if line.count("|") == 6]

    assert len(rows) == 2 + len(FieldName)  # the header and its separator


def test_a_missed_tampered_receipt_is_reported() -> None:
    assert "| Recibos alterados detectados | 3 de 4 |" in TABLE.splitlines()


def test_the_receipts_sent_to_review_have_their_share() -> None:
    assert "| Recibos sin alterar enviados a revisión | 1 de 8 (12.5%) |" in TABLE.splitlines()


def test_the_cost_has_its_mean_and_its_total() -> None:
    assert "USD 0.002250 en promedio; USD 0.0045 en total (2 llamadas)" in TABLE


def test_the_latency_is_labelled_as_model_call_time() -> None:
    (row,) = [line for line in TABLE.splitlines() if "p95" in line]

    assert row.startswith("| Tiempo de la llamada al modelo")
    assert row.endswith("| p50 950 ms; p95 3,528 ms |")


def test_the_header_line_says_what_was_measured_and_when() -> None:
    header = TABLE.splitlines()[0]

    for part in ("10 recibos", "semilla 7", "diseño A", "`some-model`", "`extraction-v9`"):
        assert part in header
    assert "2026-12-30 (UTC)" in header


def test_recordings_of_several_days_show_the_first_and_the_last() -> None:
    labels = replace(LABELS, layouts=("A", "B"), last_recorded=date(2027, 1, 2))

    header = render_table(labels, METRICS).splitlines()[0]

    assert "2026-12-30 a 2027-01-02 (UTC)" in header
    assert "diseños A, B" in header


@pytest.mark.parametrize("has_scans", [False, True])
def test_only_digital_pdfs_is_said_while_the_corpus_has_no_scan(has_scans: bool) -> None:
    table = render_table(replace(LABELS, has_scans=has_scans), METRICS)

    assert ("Solo se evaluaron PDF digitales" in table) is not has_scans


def test_only_the_text_between_the_markers_is_replaced() -> None:
    updated = replace_table(README, "new")

    assert updated == README.replace("\nold\n", "\n\nnew\n\n")
    assert replace_table(updated, "new") == updated


@pytest.mark.parametrize(
    "readme",
    [
        "# Título\n",
        "<!-- results:start -->\n",
        "<!-- results:end -->\n<!-- results:start -->\n",
        README.replace("old", "<!-- results:start -->"),
        README.replace("old", "<!-- results:end -->"),
    ],
    ids=["none", "no end", "reversed", "two starts", "two ends"],
)
def test_a_readme_without_one_pair_of_markers_is_refused(readme: str) -> None:
    with pytest.raises(ResultsNotPublished, match="results:start"):
        replace_table(readme, "new")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A copy of the committed manifest, policy, vectors, recordings and ledger."""
    shutil.copy(DATA_DIR / "manifest.json", tmp_path)
    shutil.copytree(DATA_DIR / "policy", tmp_path / "policy")
    shutil.copytree(DATA_DIR / "recordings", tmp_path / "recordings")
    return tmp_path


@pytest.fixture
def readme(tmp_path: Path) -> Path:
    path = tmp_path / "README.md"
    path.write_text(README, encoding="utf-8", newline="\n")
    return path


def edit_recordings(data: Path, edit: Any) -> None:
    """Pass every recording, as a list of dicts, to a function that changes it in place."""
    path = data / "recordings" / "extraction.jsonl"
    recordings = [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]
    edit(recordings)
    text = "".join(json.dumps(one, ensure_ascii=False) + "\n" for one in recordings)
    path.write_text(text, encoding="utf-8", newline="\n")


def text_hash(data: Path, receipt_id: str) -> str:
    entries = json.loads((data / "manifest.json").read_bytes())["receipts"]
    (found,) = [entry["text_sha256"] for entry in entries if entry["id"] == receipt_id]
    return str(found)


def test_a_repeated_run_gives_the_same_table_and_keeps_the_rest(
    data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run"], data, readme) == 0
    first = readme.read_bytes()
    assert main(["run"], data, readme) == 0

    assert readme.read_bytes() == first
    text = first.decode("utf-8")
    assert text.startswith("# Título\n\n<!-- results:start -->\n\nCorpus: 30 recibos")
    assert text.endswith("<!-- results:end -->\n\nFin\n")
    assert "`claude-haiku-5-5`" in text and "2026-12-30 (UTC)" in text
    assert "| Recibos alterados detectados | 6 de 6 |" in text
    assert capsys.readouterr().err == ""


def test_the_table_shows_the_first_and_the_last_day_of_the_recordings(
    data: Path, readme: Path
) -> None:
    edit_recordings(
        data, lambda recordings: recordings[4].update(recorded_at="2027-01-02T01:00:00Z")
    )

    assert main(["run"], data, readme) == 0

    assert "2026-12-30 a 2027-01-02 (UTC)" in readme.read_text(encoding="utf-8")


def test_the_check_passes_after_a_run_and_writes_nothing(data: Path, readme: Path) -> None:
    main(["run"], data, readme)
    current = readme.read_bytes()

    assert main(["run", "--check"], data, readme) == 0
    assert readme.read_bytes() == current


def test_line_endings_changed_by_git_do_not_make_the_table_stale(data: Path, readme: Path) -> None:
    main(["run"], data, readme)
    readme.write_bytes(readme.read_bytes().replace(b"\n", b"\r\n"))

    assert main(["run", "--check"], data, readme) == 0


def test_a_stale_table_fails_the_check_and_is_left_as_it_is(
    data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["run"], data, readme)
    stale = readme.read_text(encoding="utf-8").replace("6 de 6", "5 de 6")
    readme.write_text(stale, encoding="utf-8", newline="\n")
    capsys.readouterr()

    assert main(["run", "--check"], data, readme) == 1

    assert "the results table of README.md is stale" in capsys.readouterr().err
    assert readme.read_text(encoding="utf-8") == stale


@pytest.mark.parametrize("arguments", [["run"], ["run", "--check"]])
def test_a_missing_recording_names_the_document_and_changes_nothing(
    arguments: list[str], data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = text_hash(data, "nomina-007")

    def remove(recordings: list[dict[str, Any]]) -> None:
        recordings[:] = [one for one in recordings if one["document_sha256"] != missing]

    edit_recordings(data, remove)

    assert main(arguments, data, readme) == 1

    assert capsys.readouterr() == ("", "error: RecordingMissing in document nomina-007\n")
    assert readme.read_text(encoding="utf-8") == README


def test_a_damaged_recording_changes_nothing(
    data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_recordings(data, lambda recordings: recordings[0].pop("outcome"))

    assert main(["run"], data, readme) == 1

    assert capsys.readouterr() == ("", "error: ValidationError\n")
    assert readme.read_text(encoding="utf-8") == README


@pytest.mark.parametrize("copied", [False, True], ids=["tokens of no call", "a call used twice"])
def test_a_recording_without_a_paid_call_is_refused_as_fake(
    copied: bool, data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake, paid = text_hash(data, "nomina-003"), text_hash(data, "nomina-002")

    def invent(recordings: list[dict[str, Any]]) -> None:
        by_text = {one["document_sha256"]: one for one in recordings}
        tokens = {name: by_text[paid][name] for name in ("input_tokens", "output_tokens")}
        by_text[fake].update(tokens if copied else {"input_tokens": 1})

    edit_recordings(data, invent)

    assert main(["run"], data, readme) == 1

    assert capsys.readouterr() == ("", "error: RecordingNotPaid in document nomina-003\n")
    assert readme.read_text(encoding="utf-8") == README


@pytest.mark.parametrize(
    "ledger",
    [
        pytest.param(None, id="no ledger"),
        pytest.param({"settled": False}, id="calls that never ended"),
    ],
)
def test_a_table_needs_the_ledger_of_the_real_calls(
    ledger: dict[str, Any] | None, data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = data / "recordings" / "spend-ledger.json"
    calls = json.loads(path.read_bytes())["calls"]
    path.unlink()
    if ledger is not None:
        path.write_text(json.dumps({"calls": [call | ledger for call in calls]}), encoding="utf-8")

    assert main(["run"], data, readme) == 1

    assert capsys.readouterr().err == "error: RecordingNotPaid in document nomina-001\n"


def test_an_unused_recording_fails_only_the_check(
    data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_recordings(
        data, lambda recordings: recordings.append(recordings[0] | {"document_sha256": "0" * 64})
    )

    assert main(["run"], data, readme) == 0
    capsys.readouterr()
    assert main(["run", "--check"], data, readme) == 1

    assert capsys.readouterr().err == "error: 1 recordings are not used by the corpus\n"


def test_a_manifest_of_other_texts_is_refused(
    data: Path, readme: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = data / "manifest.json"
    changed = path.read_text(encoding="utf-8").replace(text_hash(data, "nomina-002"), "0" * 64)
    path.write_text(changed, encoding="utf-8")

    assert main(["run"], data, readme) == 1

    assert capsys.readouterr().err == "error: TextChanged in document nomina-002\n"


def test_a_scan_in_the_manifest_removes_the_digital_only_statement(
    data: Path, readme: Path
) -> None:
    path = data / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["receipts"][0]["document_type"] = "scan"
    path.write_text(json.dumps(manifest), encoding="utf-8")

    main(["run"], data, readme)

    assert "Solo se evaluaron PDF digitales" not in readme.read_text(encoding="utf-8")


def test_the_published_readme_says_that_only_digital_pdfs_were_evaluated() -> None:
    text = (DATA_DIR.parents[1] / "README.md").read_text(encoding="utf-8")

    assert "Solo se evaluaron PDF digitales" in text
