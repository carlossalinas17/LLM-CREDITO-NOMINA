"""The record command: when it may spend, what it keeps and where it stops.

The client is a stub in every test, and the ones that must not spend have none at all.
"""

import json
import logging
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from app.core.answer_question import AnswerPolicyQuestion
from app.core.policy_answer import NotInPolicy, NotInPolicyCause
from app.infrastructure.embedding_vectors import text_sha256
from app.infrastructure.replay_answer_writer import AnswerRecordingStore, ReplayAnswerWriter
from app.settings import BUDGET_MICRO_USD
from eval.__main__ import main
from eval.corpus.build import DATA_DIR, build_corpus
from eval.policy_questions import load_questions, load_trial_questions
from eval.wiring import anthropic_client, bedrock_client, policy_retriever
from tests.fakes import StubConverseClient, StubMessagesClient, text_block
from tests.ledger import write_ledger
from tests.receipts import CLEAN_EXTRACTION, response_of

APPROVED = ["record", "--live"]  # the default provider, which has no budget alert
BEDROCK = ["record", "--live", "--provider", "bedrock", "--budget-alert", "demo-alert"]
RESPONSE = json.dumps(response_of(CLEAN_EXTRACTION))
TEXT = text_block(RESPONSE)


@pytest.fixture(scope="module")
def manifest(tmp_path_factory: pytest.TempPathFactory) -> str:
    directory = tmp_path_factory.mktemp("data")
    build_corpus(directory)
    return (directory / "manifest.json").read_text(encoding="utf-8")


@pytest.fixture
def data(tmp_path: Path, manifest: str) -> Path:
    (tmp_path / "manifest.json").write_text(manifest, encoding="utf-8")
    return tmp_path


@pytest.fixture(autouse=True)
def no_client(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> None:
        pytest.fail("a client was built")

    monkeypatch.setattr("app.composition.anthropic_client", refuse)
    monkeypatch.setattr("eval.wiring.bedrock_client", refuse)
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")


def answer_with(
    client: object,
    monkeypatch: pytest.MonkeyPatch,
    builder: str = "app.composition.anthropic_client",
) -> None:
    monkeypatch.setattr(builder, lambda: client)


def recordings(data: Path) -> list[dict[str, Any]]:
    text = (data / "recordings" / "extraction.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def ledger(data: Path) -> list[dict[str, Any]]:
    text = (data / "recordings" / "spend-ledger.json").read_text(encoding="utf-8")
    calls: list[dict[str, Any]] = json.loads(text)["calls"]
    return calls


@pytest.mark.parametrize(
    ("arguments", "allowed", "missing"),
    [
        ([], "1", "--live"),
        (["--live"], None, "NOMINA_ALLOW_SPEND=1"),
        (["--live"], "true", "NOMINA_ALLOW_SPEND=1"),
        (["--provider", "anthropic"], None, "--live, NOMINA_ALLOW_SPEND=1"),
        (["--provider", "bedrock", "--budget-alert", "a"], "1", "--live"),
        (["--provider", "bedrock", "--live", "--budget-alert", "a"], None, "NOMINA_ALLOW_SPEND=1"),
        (["--provider", "bedrock", "--live"], "1", "--budget-alert <name>"),
        (["--provider", "bedrock", "--live", "--budget-alert", " "], "1", "--budget-alert <name>"),
        (
            ["--provider", "bedrock"],
            None,
            "--live, NOMINA_ALLOW_SPEND=1, --budget-alert <name>",
        ),
    ],
)
def test_a_run_without_the_whole_approval_stops_before_any_call(
    arguments: list[str],
    allowed: str | None,
    missing: str,
    data: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NOMINA_ALLOW_SPEND")
    if allowed is not None:
        monkeypatch.setenv("NOMINA_ALLOW_SPEND", allowed)

    assert main(["record", *arguments], data) == 1

    assert capsys.readouterr() == ("", f"error: the run is not approved; missing: {missing}\n")
    assert not (data / "recordings").exists()


@pytest.mark.parametrize(
    ("arguments", "builder", "client", "model_id", "region", "alert"),
    [
        pytest.param(
            [*APPROVED, *extra],
            "app.composition.anthropic_client",
            StubMessagesClient(TEXT),
            "claude-haiku-5-5",
            "workspace-default",
            "",
            id=id_,
        )
        for id_, extra in {
            "default": [],
            "anthropic": ["--provider", "anthropic"],
            "ignored alert": ["--budget-alert", "demo-alert"],
        }.items()
    ]
    + [
        pytest.param(
            BEDROCK,
            "eval.wiring.bedrock_client",
            StubConverseClient({"text": RESPONSE}),
            "global.anthropic.claude-haiku-5-5",
            "us-east-1",
            "demo-alert",
            id="bedrock",
        )
    ],
)
def test_an_approved_run_records_the_corpus_and_a_second_run_pays_nothing(
    arguments: list[str],
    builder: str,
    client: StubMessagesClient | StubConverseClient,
    model_id: str,
    region: str,
    alert: str,
    data: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answer_with(client, monkeypatch, builder)

    assert main(arguments, data) == 0

    assert capsys.readouterr() == ("30 recorded, 0 already recorded\n", "")
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    hashes = [entry["text_sha256"] for entry in manifest["receipts"]]
    assert [kept["document_sha256"] for kept in recordings(data)] == sorted(hashes)
    assert {(kept["model_id"], kept["region"]) for kept in recordings(data)} == {(model_id, region)}
    calls = ledger(data)
    assert len(calls) == 30
    # 900 and 300 tokens at USD 0.10 and USD 0.50 per million.
    assert {(call["model_id"], call["budget_alert"], call["cost_micro_usd"]) for call in calls} == {
        (model_id, alert, 240)
    }

    assert main(arguments, data) == 0

    assert capsys.readouterr().out == "0 recorded, 30 already recorded\n"
    assert len(client.requests) == len(ledger(data)) == 30


def test_the_budget_stops_the_run_and_keeps_what_was_recorded(
    data: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Three of these calls leave USD 0.0005, less than another one could cost.
    answer_with(StubMessagesClient(TEXT, input_tokens=0, output_tokens=3_333_000), monkeypatch)

    assert main(APPROVED, data) == 1

    shown = capsys.readouterr()
    assert shown.out == ""
    assert shown.err.startswith(f"error: 4999500 of {BUDGET_MICRO_USD} micro-USD are spent")
    assert len(recordings(data)) == len(ledger(data)) == 3


class FailingClient:
    def __init__(self) -> None:
        self.calls = 0
        self.messages = self

    def create(self, **request: Any) -> dict[str, Any]:
        self.calls += 1
        raise ConnectionError(str(request["messages"]))


def test_a_failing_call_stops_the_run_without_showing_the_document(
    data: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FailingClient()
    answer_with(client, monkeypatch)

    assert main(APPROVED, data) == 1

    assert capsys.readouterr() == ("", "error: ConnectionError in document nomina-001\n")
    assert client.calls == 1

    answer_with(StubMessagesClient(TEXT), monkeypatch)
    assert main(APPROVED, data) == 0
    assert capsys.readouterr().out == "30 recorded, 0 already recorded\n"
    assert [call["settled"] for call in ledger(data)] == [False] + [True] * 30


def test_a_text_that_is_not_the_one_of_the_manifest_stops_the_run_before_any_call(
    data: Path, manifest: str, capsys: pytest.CaptureFixture[str]
) -> None:
    changed = json.loads(manifest)
    changed["receipts"][29]["text_sha256"] = "0" * 64
    (data / "manifest.json").write_text(json.dumps(changed), encoding="utf-8")

    assert main(APPROVED, data) == 1

    assert capsys.readouterr() == ("", "error: TextChanged in document nomina-030\n")
    assert not (data / "recordings").exists()


@pytest.mark.parametrize("approved", [APPROVED, BEDROCK], ids=["anthropic", "bedrock"])
def test_only_an_approved_run_needs_the_package_of_its_provider(
    approved: list[str],
    data: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.composition.anthropic_client", anthropic_client)
    monkeypatch.setattr("eval.wiring.bedrock_client", bedrock_client)
    for package in ("anthropic", "boto3"):
        monkeypatch.setitem(sys.modules, package, None)  # importing it fails, installed or not

    assert main(["corpus"], data) == 0
    assert main([option for option in approved if option != "--live"], data) == 1
    assert "not approved" in capsys.readouterr().err

    assert main(approved, data) == 1
    assert capsys.readouterr().err == "error: ModuleNotFoundError\n"
    assert not (data / "recordings").exists()


def test_the_anthropic_client_makes_one_attempt_and_is_given_no_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = ModuleType("anthropic")
    built: dict[str, Any] = {}

    def client(**options: Any) -> SimpleNamespace:
        built.update(options)
        return SimpleNamespace(api_key="synthetic", auth_token=None, credentials=None)

    monkeypatch.setattr(package, "Anthropic", client, raising=False)
    monkeypatch.setitem(sys.modules, "anthropic", package)

    anthropic_client()

    # Equal, not "contains": the SDK finds the credentials, so the code never holds them.
    # A retry could be charged again, and the guard counts one call.
    assert built == {"timeout": 300, "max_retries": 0}


def test_a_run_without_credentials_stops_before_a_call_is_counted(
    data: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The package accepts it, and would fail in the first call, after the guard counted it."""
    package = ModuleType("anthropic")
    without = SimpleNamespace(api_key=None, auth_token=None, credentials=None)
    monkeypatch.setattr(package, "Anthropic", lambda **options: without, raising=False)
    monkeypatch.setitem(sys.modules, "anthropic", package)
    monkeypatch.setattr("app.composition.anthropic_client", anthropic_client)
    build_corpus(data)

    assert main(APPROVED, data) == 1

    assert capsys.readouterr().err == "error: CredentialsMissing\n"
    assert not (data / "recordings").exists()


def test_the_bedrock_client_makes_one_attempt_and_waits_for_a_slow_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: dict[str, Any] = {}
    boto3, config = ModuleType("boto3"), ModuleType("botocore.config")
    monkeypatch.setattr(
        boto3, "client", lambda name, config: built.update(name=name, **config), raising=False
    )
    monkeypatch.setattr(config, "Config", lambda **options: options, raising=False)
    monkeypatch.setitem(sys.modules, "boto3", boto3)
    monkeypatch.setitem(sys.modules, "botocore", ModuleType("botocore"))
    monkeypatch.setitem(sys.modules, "botocore.config", config)

    bedrock_client()

    assert (built["name"], built["region_name"]) == ("bedrock-runtime", "us-east-1")
    # A retry could be charged again, and the guard counts one call.
    assert built["retries"] == {"total_max_attempts": 1}
    assert built["read_timeout"] >= 120


# The policy questions: the frozen ones and the trial ones, each with its own file.

POLICY = [*APPROVED, "--target", "policy"]
TRIALS = [*APPROVED, "--target", "policy-trials"]
BOTH_TARGETS = pytest.mark.parametrize("target", [POLICY, TRIALS], ids=["policy", "trials"])
NO_ANSWER = text_block('{"answer": null, "citations": []}')
RFC = "ZUQX850230AB4"

type Edit = Callable[[Any], object]


@pytest.fixture
def policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The committed policy, questions and vectors. The embedding model must not be loaded."""

    def refuse(download: bool = False) -> None:
        pytest.fail("the embedding model was loaded")

    monkeypatch.setattr("app.composition.embedding_model", refuse)
    shutil.copytree(DATA_DIR / "policy", tmp_path / "policy")
    return tmp_path


def answers(data: Path, name: str) -> list[dict[str, Any]]:
    text = (data / "recordings" / f"policy-{name}.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def edit_questions(data: Path, name: str, edit: Edit) -> None:
    path = data / "policy" / name
    questions = json.loads(path.read_text(encoding="utf-8"))
    edit(questions)
    path.write_text(json.dumps(questions), encoding="utf-8")


def edit_vectors(data: Path, edit: Edit) -> None:
    """Edit the lines of the file by subject. A line that is removed is a missing vector."""
    path = data / "policy" / "embeddings.jsonl"
    lines = {
        line["subject"]: line for line in map(json.loads, path.read_text("utf-8").splitlines())
    }
    edit(lines)
    path.write_text("".join(f"{json.dumps(line)}\n" for line in lines.values()), encoding="utf-8")


@BOTH_TARGETS
@pytest.mark.parametrize(
    ("dropped", "allowed", "missing"),
    [("--live", "1", "--live"), (None, "0", "NOMINA_ALLOW_SPEND=1")],
)
def test_a_run_of_questions_needs_its_own_approval(
    target: list[str],
    dropped: str | None,
    allowed: str,
    missing: str,
    policy: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", allowed)

    assert main([option for option in target if option != dropped], policy) == 1

    assert capsys.readouterr() == ("", f"error: the run is not approved; missing: {missing}\n")
    assert not (policy / "recordings").exists()


@BOTH_TARGETS
def test_a_provider_without_an_answer_writer_stops_before_anything_is_read(
    target: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The directory is empty, so any other step would fail first with its own error."""
    assert main([*target, "--provider", "bedrock", "--budget-alert", "demo-alert"], tmp_path) == 1

    shown = "error: bedrock has no answer writer for the policy questions\n"
    assert capsys.readouterr() == ("", shown)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("target", "name", "total"), [(POLICY, "answers", 20), (TRIALS, "trials", 4)]
)
def test_an_approved_run_records_each_question_and_a_second_run_pays_nothing(
    target: list[str],
    name: str,
    total: int,
    policy: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = StubMessagesClient(NO_ANSWER)
    answer_with(client, monkeypatch)
    for package in ("fastembed", "huggingface_hub"):
        monkeypatch.setitem(sys.modules, package, None)  # importing it fails, installed or not

    assert main(target, policy) == 0

    assert capsys.readouterr() == (f"{total} recorded, 0 already recorded\n", "")
    files = sorted(path.name for path in (policy / "recordings").iterdir())
    assert files == sorted([f"policy-{name}.jsonl", "spend-ledger.json"])
    kept = answers(policy, name)
    assert {(one["model_id"], one["region"], one["outcome"]) for one in kept} == {
        ("claude-haiku-5-5", "workspace-default", "ok")
    }
    assert len(kept) == len(ledger(policy)) == total

    assert main(target, policy) == 0

    assert capsys.readouterr().out == f"0 recorded, {total} already recorded\n"
    assert len(client.requests) == len(ledger(policy)) == total


@BOTH_TARGETS
def test_the_use_case_replays_every_question_that_was_recorded(
    target: list[str], policy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So the run sent the passages of the hybrid, in the order in which the use case sends them."""
    answer_with(StubMessagesClient(NO_ANSWER), monkeypatch)
    assert main(target, policy) == 0
    trials = target is TRIALS
    path = policy / "recordings" / ("policy-trials.jsonl" if trials else "policy-answers.jsonl")
    writer = ReplayAnswerWriter(AnswerRecordingStore(path), "claude-haiku-5-5")
    use_case = AnswerPolicyQuestion(policy_retriever(policy), writer)
    questions = load_trial_questions(policy) if trials else load_questions(policy)

    outcomes = [use_case.execute(question.text).outcome for question in questions]

    assert outcomes == [NotInPolicy(NotInPolicyCause.NO_ANSWER_FOUND)] * (4 if trials else 20)


def test_a_trial_run_leaves_the_published_file_as_it_was(
    policy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer_with(StubMessagesClient(NO_ANSWER), monkeypatch)
    assert main(POLICY, policy) == 0
    published = (policy / "recordings" / "policy-answers.jsonl").read_bytes()

    assert main(TRIALS, policy) == 0

    assert (policy / "recordings" / "policy-answers.jsonl").read_bytes() == published
    recorded = {one["message_sha256"] for one in answers(policy, "answers")}
    assert recorded.isdisjoint(one["message_sha256"] for one in answers(policy, "trials"))
    assert len(ledger(policy)) == 24


def test_a_rejected_response_is_a_result_and_is_not_asked_again(
    policy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = StubMessagesClient(text_block("not JSON"))
    answer_with(client, monkeypatch)

    assert main(TRIALS, policy) == main(TRIALS, policy) == 0

    assert [one["rejection_code"] for one in answers(policy, "trials")] == ["malformed"] * 4
    assert len(client.requests) == len(ledger(policy)) == 4


class FailingAfter(StubMessagesClient):
    """Answers some calls, and then fails with an error that repeats the whole request."""

    def __init__(self, answered: int) -> None:
        super().__init__(NO_ANSWER)
        self._answered = answered

    def create(self, **request: Any) -> Any:
        response = super().create(**request)
        if len(self.requests) > self._answered:
            raise ConnectionError(str(request["messages"]))
        return response


def test_the_first_failed_call_stops_the_run_and_the_next_run_continues_it(
    policy: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FailingAfter(2)
    answer_with(client, monkeypatch)

    assert main(POLICY, policy) == 1

    assert capsys.readouterr() == ("", "error: ConnectionError in question Q03\n")
    assert len(client.requests) == 3
    assert len(answers(policy, "answers")) == 2

    answer_with(StubMessagesClient(NO_ANSWER), monkeypatch)
    assert main(POLICY, policy) == 0
    assert capsys.readouterr().out == "18 recorded, 2 already recorded\n"
    settled = [call["settled"] for call in ledger(policy)]
    assert settled == [True, True, False] + [True] * 18  # the failed call stays counted


def test_the_budget_stops_the_questions_and_keeps_what_was_recorded(
    policy: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = StubMessagesClient(NO_ANSWER, input_tokens=0, output_tokens=3_333_000)
    answer_with(client, monkeypatch)

    assert main(POLICY, policy) == 1

    shown = capsys.readouterr()
    assert shown.out == ""
    assert shown.err.startswith(f"error: 4999500 of {BUDGET_MICRO_USD} micro-USD are spent")
    assert len(client.requests) == len(answers(policy, "answers")) == len(ledger(policy)) == 3


@pytest.mark.parametrize(
    ("target", "name", "subject"),
    [(POLICY, "questions.json", "question:Q01"), (TRIALS, "trial-questions.json", "trial:T1")],
    ids=["policy", "trials"],
)
def test_a_failing_call_shows_neither_the_question_nor_its_personal_data(
    target: list[str],
    name: str,
    subject: str,
    policy: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caplog.set_level(logging.DEBUG)
    text = f"¿Cuál es el tope para {RFC}?"
    edit_questions(policy, name, lambda questions: questions[0].update(text=text))
    edit_vectors(policy, lambda lines: lines[subject].update(text_sha256=text_sha256(text)))
    client = FailingAfter(0)
    answer_with(client, monkeypatch)

    assert main(target, policy) == 1

    assert RFC in str(client.requests)
    # Equal, not "contains": no part of the question, a passage or an answer fits in it.
    question_id = subject.partition(":")[2]
    assert capsys.readouterr() == ("", f"error: ConnectionError in question {question_id}\n")
    assert RFC not in caplog.text


@BOTH_TARGETS
@pytest.mark.parametrize(
    ("name", "edit", "shown"),
    [
        (
            "questions.json",
            lambda questions: questions[14].update(accepted_clauses=[8]),
            "unexpected_answer in question Q15",
        ),
        (
            "trial-questions.json",
            lambda trials: trials[1].update(text="¿Cuál es el tope de descuento?"),
            "in_the_frozen_set in question T2",
        ),
    ],
    ids=["frozen", "trial"],
)
def test_both_question_files_are_validated_before_any_call(
    target: list[str],
    name: str,
    edit: Edit,
    shown: str,
    policy: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    edit_questions(policy, name, edit)

    assert main(target, policy) == 1

    assert capsys.readouterr() == ("", f"error: {shown}\n")
    assert not (policy / "recordings").exists()


@BOTH_TARGETS
@pytest.mark.parametrize(
    ("edit", "shown"),
    [
        (lambda lines: lines.pop("trial:T4"), "missing vector of trial T4"),
        (lambda lines: lines.pop("question:Q20"), "missing vector of question Q20"),
        (lambda lines: lines["clause:9"].update(text_sha256="0"), "stale vector of clause 9"),
        (lambda lines: lines["question:Q01"].update(model_id="m"), "stale vector of question Q01"),
        (lambda lines: lines["trial:T1"].update(vector=[1.0]), "malformed vector of trial T1"),
        (lambda lines: lines["clause:1"].pop("vector"), "ValidationError"),
    ],
    ids=["missing trial", "missing question", "text", "model", "malformed", "not parsed"],
)
def test_a_vector_that_cannot_be_used_stops_the_run_before_any_call(
    target: list[str], edit: Edit, shown: str, policy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_vectors(policy, edit)

    assert main(target, policy) == 1

    assert capsys.readouterr() == ("", f"error: {shown}\n")
    assert not (policy / "recordings").exists()


def test_a_damaged_recording_file_stops_the_run_before_any_call(
    policy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (policy / "recordings").mkdir()
    (policy / "recordings" / "policy-answers.jsonl").write_text(f"{RFC}\n", encoding="utf-8")

    assert main(POLICY, policy) == 1

    assert capsys.readouterr() == ("", "error: ValidationError\n")


# The cap of calls of Milestone 3, for every command that spends.

CAPPED_COMMANDS = pytest.mark.parametrize(
    ("arguments", "builder", "client", "recorded"),
    [
        (
            APPROVED,
            "app.composition.anthropic_client",
            lambda: StubMessagesClient(TEXT),
            "extraction.jsonl",
        ),
        (
            BEDROCK,
            "eval.wiring.bedrock_client",
            lambda: StubConverseClient({"text": RESPONSE}),
            "extraction.jsonl",
        ),
        (
            POLICY,
            "app.composition.anthropic_client",
            lambda: StubMessagesClient(NO_ANSWER),
            "policy-answers.jsonl",
        ),
        (
            TRIALS,
            "app.composition.anthropic_client",
            lambda: StubMessagesClient(NO_ANSWER),
            "policy-trials.jsonl",
        ),
    ],
    ids=["receipts", "receipts with bedrock", "policy", "policy-trials"],
)
CAP_MESSAGE = "error: 91 calls are in the ledger and the cap is 91 calls, whatever money is left\n"
type NewClient = Callable[[], StubMessagesClient | StubConverseClient]


@CAPPED_COMMANDS
def test_a_command_makes_no_call_when_the_ledger_has_91(
    arguments: list[str],
    builder: str,
    client: NewClient,
    recorded: str,
    data: Path,
    policy: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = data / "recordings" / "spend-ledger.json"
    write_ledger(path, settled=60, unsettled=31)
    before = path.read_bytes()
    stub = client()
    answer_with(stub, monkeypatch, builder)

    assert main(arguments, data) == 1

    assert capsys.readouterr() == ("", CAP_MESSAGE)
    assert stub.requests == []
    assert path.read_bytes() == before
    assert not (data / "recordings" / recorded).exists()


@CAPPED_COMMANDS
def test_a_command_makes_one_call_when_the_ledger_has_90_and_keeps_its_recording(
    arguments: list[str],
    builder: str,
    client: NewClient,
    recorded: str,
    data: Path,
    policy: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_ledger(data / "recordings" / "spend-ledger.json", settled=90)
    stub = client()
    answer_with(stub, monkeypatch, builder)

    assert main(arguments, data) == 1

    assert capsys.readouterr() == ("", CAP_MESSAGE)
    assert len(stub.requests) == 1
    assert len(ledger(data)) == 91
    assert len((data / "recordings" / recorded).read_text(encoding="utf-8").splitlines()) == 1
