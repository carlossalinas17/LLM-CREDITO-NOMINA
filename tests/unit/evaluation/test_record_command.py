"""The record command: when it may spend, what it keeps and where it stops.

The client is a stub in every test, and the ones that must not spend have none at all.
"""

import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from app.settings import BUDGET_MICRO_USD
from eval.__main__ import main
from eval.corpus.build import build_corpus
from eval.wiring import anthropic_client, bedrock_client
from tests.fakes import StubConverseClient, StubMessagesClient, text_block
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

    monkeypatch.setattr("eval.wiring.anthropic_client", refuse)
    monkeypatch.setattr("eval.wiring.bedrock_client", refuse)
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")


def answer_with(
    client: object, monkeypatch: pytest.MonkeyPatch, builder: str = "anthropic_client"
) -> None:
    monkeypatch.setattr(f"eval.wiring.{builder}", lambda: client)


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
            "anthropic_client",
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
            "bedrock_client",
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
    monkeypatch.setattr("eval.wiring.anthropic_client", anthropic_client)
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
    monkeypatch.setattr(
        package, "Anthropic", lambda **options: built.update(options), raising=False
    )
    monkeypatch.setitem(sys.modules, "anthropic", package)

    anthropic_client()

    # Equal, not "contains": the SDK finds the credentials, so the code never holds them.
    # A retry could be charged again, and the guard counts one call.
    assert built == {"timeout": 300, "max_retries": 0}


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
