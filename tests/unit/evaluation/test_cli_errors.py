"""The command line: an error shows its type and the document id, never data of a receipt."""

from pathlib import Path

import pytest

from eval.__main__ import main
from eval.corpus.records import PrintedReceipt, SyntheticReceipt


def fail_with_the_receipt(receipt: SyntheticReceipt | PrintedReceipt) -> bytes:
    raise KeyError(f"NETO A PAGAR {receipt}")


def test_the_command_reports_how_many_receipts_it_wrote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["corpus"], tmp_path) == 0

    assert capsys.readouterr() == ("30 receipts written\n", "")
    assert len(list((tmp_path / "corpus").glob("*.pdf"))) == 30


@pytest.mark.parametrize("step", ["render_layout_a", "write_cfdi"])
def test_a_failing_document_is_named_without_its_data(
    step: str, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(f"eval.corpus.build.{step}", fail_with_the_receipt)

    assert main(["corpus"], tmp_path) == 1

    # Equal, not "contains": no name, identifier, amount or source text fits in it.
    assert capsys.readouterr() == ("", "error: KeyError in document nomina-001\n")


def test_a_pdf_that_cannot_be_read_back_stops_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("eval.corpus.build.render_layout_a", lambda receipt: b"")

    assert main(["corpus"], tmp_path) == 1

    assert capsys.readouterr().err == "error: ValueError in document nomina-001\n"
    assert not (tmp_path / "manifest.json").exists()


def test_an_error_outside_any_document_shows_only_its_type(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "corpus").write_text("a file where the directory should be", encoding="utf-8")

    assert main(["corpus"], tmp_path) == 1

    assert capsys.readouterr() == ("", "error: FileExistsError\n")
