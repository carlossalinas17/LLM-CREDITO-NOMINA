"""The launcher of the manual checks: live results without a provider, a key or the real ledger."""

import hashlib
import json
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from app.settings import DATA_DIR
from tests.manual_live_app import AMOUNT_PDF, MARKUP, MARKUP_PDF, live_app, main
from tests.page import visit


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    with live_app(tmp_path) as app:
        yield app


def calls_of(data: Path) -> list[dict[str, Any]]:
    ledger = data / "recordings" / "spend-ledger.json"
    calls: list[dict[str, Any]] = json.loads(ledger.read_bytes())["calls"]
    return calls


def contents_of(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*")
        if path.is_file()
    }


def test_the_amount_of_a_live_receipt_is_printed(app: FastAPI, tmp_path: Path) -> None:
    step = {"files": {"pdf": str(tmp_path / AMOUNT_PDF)}, "click": "ask-upload"}

    shown = visit(app, step)["seen"][-1]

    assert shown["mode"] == "Modo local con llamadas reales al modelo"
    assert shown["result"]["origin"] == "Respuesta en vivo"
    assert "$2,800.00" in shown["result"]["verdict"]["lines"]
    # The reply of a real call can take long, so the bar stays in the step of the model.
    waiting = [step["value"] for step in shown["progress"] if not step["answered"]]
    assert all(int(value.removesuffix("%")) < 55 for value in waiting)


def test_markup_in_a_value_is_shown_as_its_characters(app: FastAPI, tmp_path: Path) -> None:
    step = {"files": {"pdf": str(tmp_path / MARKUP_PDF)}, "click": "ask-upload"}

    shown = visit(app, step)["seen"][-1]

    (name,) = [row for row in shown["result"]["rows"] if row["name"] == "Nombre del empleado"]
    assert name["read"] == [MARKUP, MARKUP]
    assert "img" not in shown["tags"]


def test_a_question_and_its_answer_are_text_too(app: FastAPI) -> None:
    question = f"¿Cuál es el tope de descuento? {MARKUP}"

    asked = {"set": {"free-text": question}, "click": "ask-free-text"}
    shown = visit(app, {"click": "nomina-004"}, asked)["seen"][-1]

    answer = shown["answer"]
    assert (answer["question"], answer["origin"]) == (question, "Respuesta en vivo")
    assert "img" not in shown["tags"]


def test_only_the_temporary_ledger_changes(app: FastAPI, tmp_path: Path) -> None:
    published, calls = contents_of(DATA_DIR), len(calls_of(tmp_path / "data"))

    visit(app, {"files": {"pdf": str(tmp_path / AMOUNT_PDF)}, "click": "ask-upload"})

    assert len(calls_of(tmp_path / "data")) == calls + 1
    assert contents_of(DATA_DIR) == published
    assert "recordings/spend-ledger.json" in published
    assert "NOMINA_ALLOW_SPEND" not in os.environ


def test_the_command_listens_on_this_machine_and_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    started: list[tuple[str, int]] = []

    def note(app: FastAPI, host: str, port: int, **options: Any) -> None:
        started.append((host, port))
        written = [path.name for path in tmp_path.rglob("*.pdf") if path.parent.name != "corpus"]
        assert sorted(written) == sorted([AMOUNT_PDF, MARKUP_PDF])

    monkeypatch.setattr("uvicorn.run", note)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    main(["--port", "8123"])

    assert started == [("127.0.0.1", 8123)]
    printed = capsys.readouterr().out
    assert AMOUNT_PDF in printed and MARKUP_PDF in printed
    assert list(tmp_path.iterdir()) == []
