"""One run publishes the receipts and the policy questions, or it changes nothing.

Everything runs over a copy of the committed policy, vectors, recordings and ledger.
"""

import hashlib
import json
import shutil
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.core.answer_question import passages_to_send
from app.infrastructure.hybrid_retriever import HybridRetriever
from app.infrastructure.replay_answer_writer import message_sha256
from app.settings import EMBEDDING_DIMENSIONS
from eval.__main__ import main
from eval.corpus.build import DATA_DIR
from eval.policy_questions import load_questions
from eval.wiring import policy_retriever

type Line = dict[str, Any]

README = "# Título\n\n<!-- results:start -->\nold\n<!-- results:end -->\n\nFin\n"
SECTION = "\n\n### Preguntas sobre la política de crédito\n\n"
# SHA-256 of the tables between the markers of the README at the tag v0.1.0.
RECEIPT_TABLES = "0e64a6655f78971b532cdbfc416946ee48b45b4be1e9d919dda204155baff6c5"
RUN, CHECK = ["run"], ["run", "--check"]
BOTH_MODES = pytest.mark.parametrize("arguments", [RUN, CHECK], ids=["run", "check"])

type Output = pytest.CaptureFixture[str]


@pytest.fixture(autouse=True)
def no_account_and_no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a client was built or a connection was opened")

    for client in (
        "app.composition.anthropic_client",
        "app.composition.embedding_model",
        "eval.wiring.bedrock_client",
    ):
        monkeypatch.setattr(client, refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setitem(sys.modules, "fastembed", None)  # importing it fails, as in CI
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    shutil.copy(DATA_DIR / "manifest.json", tmp_path)
    for name in ("policy", "recordings"):
        shutil.copytree(DATA_DIR / name, tmp_path / name)
    return tmp_path


@pytest.fixture
def readme(tmp_path: Path) -> Path:
    path = tmp_path / "README.md"
    path.write_text(README, encoding="utf-8", newline="\n")
    return path


def answers_of(data: Path) -> Path:
    return data / "recordings" / "policy-answers.jsonl"


def vectors_of(data: Path) -> Path:
    return data / "policy" / "embeddings.jsonl"


def edit_lines(path: Path, edit: Callable[[list[Line]], object]) -> None:
    """Pass every line, as a list of dicts, to a function that changes it in place."""
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]
    edit(lines)
    text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
    path.write_text(text, encoding="utf-8", newline="\n")


def edit_answer(data: Path, question_id: str, changes: Line) -> None:
    """Change the recording of one question, which is found by the message that was sent."""
    (text,) = [one.text for one in load_questions(data) if one.id == question_id]
    sent = message_sha256(text, passages_to_send(policy_retriever(data), text))

    def edit(lines: list[Line]) -> None:
        (recording,) = [line for line in lines if line["message_sha256"] == sent]
        recording.update(changes)

    edit_lines(answers_of(data), edit)


def edit_vector(data: Path, subject: str, changes: Line | None) -> None:
    """Change one line by hand, or delete it when there are no changes."""

    def edit(lines: list[Line]) -> None:
        (line,) = [line for line in lines if line["subject"] == subject]
        if changes is None:
            lines.remove(line)
        else:
            line.update(changes)

    edit_lines(vectors_of(data), edit)


def assert_nothing_is_published(
    arguments: list[str], data: Path, readme: Path, capsys: Output, error: str
) -> None:
    before = readme.read_bytes()

    assert main(arguments, data, readme) == 1

    assert capsys.readouterr() == ("", f"error: {error}\n")
    assert readme.read_bytes() == before


def test_a_repeated_run_writes_both_evaluations_and_the_same_block(
    data: Path, readme: Path, capsys: Output
) -> None:
    assert main(RUN, data, readme) == 0
    first = readme.read_bytes()
    assert main(RUN, data, readme) == 0

    assert readme.read_bytes() == first
    block = first.decode("utf-8").split("<!-- results:start -->\n\n")[1]
    receipts, policy = block.split("\n\n<!-- results:end -->")[0].split(SECTION)
    assert hashlib.sha256(receipts.encode("utf-8")).hexdigest() == RECEIPT_TABLES
    assert policy.startswith("20 preguntas sobre una política ficticia de 20 cláusulas.")
    assert "`claude-haiku-5-5`" in policy and "`policy-answer-v1`" in policy
    assert "Fecha de grabación: 2026-12-30 (UTC). Llamadas al modelo: 20." in policy
    assert "| Solo BM25 | 10 de 14 |" in policy
    message = "30 receipts and 20 questions measured, the results of README.md are up to date\n"
    assert capsys.readouterr() == (message * 2, "")


def test_the_check_passes_after_a_run_and_writes_nothing(data: Path, readme: Path) -> None:
    """Without credentials, network or embedding model: the fixture of this file refuses them."""
    main(RUN, data, readme)
    before = {path: path.read_bytes() for path in data.rglob("*") if path.is_file()}

    assert main(CHECK, data, readme) == 0

    assert {path: path.read_bytes() for path in data.rglob("*") if path.is_file()} == before


def test_a_stale_policy_count_fails_the_check(data: Path, readme: Path, capsys: Output) -> None:
    main(RUN, data, readme)
    stale = readme.read_text(encoding="utf-8").replace("Solo BM25 | 10 de", "Solo BM25 | 11 de")
    readme.write_text(stale, encoding="utf-8", newline="\n")
    capsys.readouterr()

    assert_nothing_is_published(
        CHECK,
        data,
        readme,
        capsys,
        "the results table of README.md is stale; run: python -m eval run",
    )


@BOTH_MODES
def test_a_missing_policy_recording_names_the_question(
    arguments: list[str], data: Path, readme: Path, capsys: Output
) -> None:
    edit_answer(data, "Q07", {"message_sha256": "0" * 64})

    assert_nothing_is_published(arguments, data, readme, capsys, "RecordingMissing in question Q07")


@BOTH_MODES
def test_a_damaged_policy_file_fails_as_a_whole(
    arguments: list[str], data: Path, readme: Path, capsys: Output
) -> None:
    edit_lines(answers_of(data), lambda lines: lines[3].pop("outcome"))

    assert_nothing_is_published(arguments, data, readme, capsys, "ValidationError")


@BOTH_MODES
def test_a_fake_response_is_refused(
    arguments: list[str], data: Path, readme: Path, capsys: Output
) -> None:
    edit_answer(data, "Q11", {"input_tokens": 1})

    assert_nothing_is_published(arguments, data, readme, capsys, "RecordingNotPaid in question Q11")


@BOTH_MODES
def test_one_call_does_not_pay_for_a_receipt_and_a_question(
    arguments: list[str], data: Path, readme: Path, capsys: Output
) -> None:
    receipts = (data / "recordings" / "extraction.jsonl").read_text(encoding="utf-8")
    receipt = json.loads(receipts.split("\n")[0])
    tokens = {name: receipt[name] for name in ("model_id", "input_tokens", "output_tokens")}
    calls = json.loads((data / "recordings" / "spend-ledger.json").read_bytes())["calls"]
    assert len([call for call in calls if tokens.items() <= call.items()]) == 1
    edit_answer(data, "Q02", tokens)

    assert_nothing_is_published(arguments, data, readme, capsys, "RecordingNotPaid in question Q02")


def test_an_unused_policy_recording_fails_only_the_check(
    data: Path, readme: Path, capsys: Output
) -> None:
    def add_two(lines: list[Line]) -> None:
        lines += [lines[0] | {"message_sha256": digit * 64} for digit in "01"]

    edit_lines(answers_of(data), add_two)

    assert main(RUN, data, readme) == 0
    capsys.readouterr()

    assert_nothing_is_published(
        CHECK, data, readme, capsys, "2 recordings are not used by the policy questions"
    )


def test_a_question_without_passages_needs_no_recording(
    data: Path, readme: Path, capsys: Output, monkeypatch: pytest.MonkeyPatch
) -> None:
    (capital,) = [one.text for one in load_questions(data) if one.id == "Q19"]
    retrieve = HybridRetriever.retrieve
    monkeypatch.setattr(
        HybridRetriever,
        "retrieve",
        lambda self, question: [] if question == capital else retrieve(self, question),
    )

    assert main(RUN, data, readme) == 0

    assert "Llamadas al modelo: 19." in readme.read_text(encoding="utf-8")
    capsys.readouterr()
    # Its recording is now left over, which is what the check reports.
    assert_nothing_is_published(
        CHECK, data, readme, capsys, "1 recordings are not used by the policy questions"
    )


def test_the_trial_recordings_are_never_read(data: Path, readme: Path) -> None:
    main(RUN, data, readme)
    trials = data / "recordings" / "policy-trials.jsonl"
    assert len(trials.read_text(encoding="utf-8").splitlines()) == 4
    trials.write_text("not a recording\n", encoding="utf-8")

    assert main(CHECK, data, readme) == 0


def test_a_check_that_changes_an_outcome_makes_the_block_stale_without_a_new_recording(
    data: Path, readme: Path, capsys: Output, monkeypatch: pytest.MonkeyPatch
) -> None:
    main(RUN, data, readme)
    published = readme.read_text(encoding="utf-8")
    capsys.readouterr()
    monkeypatch.setattr("app.core.citation_check.MIN_QUOTE_WORDS", 1_000)

    assert_nothing_is_published(
        CHECK,
        data,
        readme,
        capsys,
        "the results table of README.md is stale; run: python -m eval run",
    )
    assert main(RUN, data, readme) == 0  # the same recordings give the new outcome
    withheld = readme.read_text(encoding="utf-8")
    assert "| Respuestas correctas | 0 de 14 |" in withheld
    assert "| Respuestas correctas | 0 de 14 |" not in published


BAD_VECTORS = {
    "missing": None,
    "stale": {"text_sha256": "0" * 64},
    "malformed": {"vector": [0.0] * EMBEDDING_DIMENSIONS},
}


@BOTH_MODES
@pytest.mark.parametrize("subject", ["clause:9", "question:Q05", "trial:T2"])
@pytest.mark.parametrize("problem", list(BAD_VECTORS))
def test_a_bad_vector_is_named_and_nothing_is_published(
    problem: str,
    subject: str,
    arguments: list[str],
    data: Path,
    readme: Path,
    capsys: Output,
) -> None:
    edit_vector(data, subject, BAD_VECTORS[problem])

    assert_nothing_is_published(
        arguments, data, readme, capsys, f"{problem} vector of {subject.replace(':', ' ')}"
    )


@BOTH_MODES
def test_a_question_edited_after_its_vector_is_named(
    arguments: list[str], data: Path, readme: Path, capsys: Output
) -> None:
    path = data / "policy" / "questions.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("tasa de interés anual?", "tasa anual?"), encoding="utf-8")

    assert_nothing_is_published(arguments, data, readme, capsys, "stale vector of question Q05")


@BOTH_MODES
def test_a_vector_file_that_cannot_be_parsed_names_nothing(
    arguments: list[str], data: Path, readme: Path, capsys: Output
) -> None:
    vectors_of(data).write_bytes(vectors_of(data).read_bytes()[:-20])

    assert_nothing_is_published(arguments, data, readme, capsys, "ValidationError")


def test_the_vectors_are_checked_before_any_recording(
    data: Path, readme: Path, capsys: Output
) -> None:
    edit_lines(data / "recordings" / "extraction.jsonl", list.clear)
    edit_vector(data, "clause:20", None)

    assert_nothing_is_published(RUN, data, readme, capsys, "missing vector of clause 20")


def edit_calls(data: Path, edit: Callable[[list[Line]], object]) -> None:
    path = data / "recordings" / "spend-ledger.json"
    calls = json.loads(path.read_bytes())["calls"]
    edit(calls)
    path.write_text(json.dumps({"calls": calls}), encoding="utf-8")


def test_the_calls_without_a_published_recording_are_not_an_error(data: Path, readme: Path) -> None:
    published = len(answers_of(data).read_text(encoding="utf-8").splitlines())
    receipts = (data / "recordings" / "extraction.jsonl").read_text(encoding="utf-8")
    recorded = published + len(receipts.splitlines())
    counted: list[int] = []

    def add(calls: list[Line]) -> None:
        counted.append(len(calls))
        calls += [calls[-1] | {"input_tokens": 7}, calls[-1] | {"settled": False}]

    edit_calls(data, add)

    assert counted[0] > recorded  # the trials are already left over in the committed ledger
    assert main(RUN, data, readme) == 0
    assert main(CHECK, data, readme) == 0


def test_a_question_needs_a_call_that_was_settled(data: Path, readme: Path, capsys: Output) -> None:
    edit_calls(data, lambda calls: calls[41].update(settled=False))  # the first published one

    assert_nothing_is_published(RUN, data, readme, capsys, "RecordingNotPaid in question Q01")


def test_one_call_does_not_pay_for_two_questions(data: Path, readme: Path, capsys: Output) -> None:
    """The first one uses the call, so the second one has none left."""
    lines = answers_of(data).read_text(encoding="utf-8").splitlines()
    tokens = {name: json.loads(lines[0])[name] for name in ("input_tokens", "output_tokens")}
    edit_answer(data, "Q19", tokens)

    assert_nothing_is_published(RUN, data, readme, capsys, "RecordingNotPaid in question Q19")


def test_line_endings_changed_by_git_do_not_make_the_block_stale(data: Path, readme: Path) -> None:
    main(RUN, data, readme)
    windows = readme.read_bytes().replace(b"\n", b"\r\n")
    readme.write_bytes(windows)
    for path in (answers_of(data), vectors_of(data), data / "policy" / "politica-credito.md"):
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    assert main(CHECK, data, readme) == 0
    assert readme.read_bytes() == windows


def test_the_text_outside_the_markers_is_kept(data: Path, readme: Path) -> None:
    readme.write_text(
        README.replace("Fin", "| Solo BM25 | texto fijo |"), encoding="utf-8", newline="\n"
    )

    main(RUN, data, readme)

    text = readme.read_text(encoding="utf-8")
    assert text.startswith("# Título\n\n<!-- results:start -->\n\nCorpus: 30 recibos")
    assert text.endswith("\n\n<!-- results:end -->\n\n| Solo BM25 | texto fijo |\n")
