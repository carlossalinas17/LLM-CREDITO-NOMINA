"""How the demo starts: public unless a local mode is asked for, and a local mode stays here.

No test has a real client: the package of the provider is replaced, and so is the server.
"""

import os
import shutil
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from app.api.__main__ import main
from app.api.config import ConfigRefused, DemoConfig, demo_config
from app.composition import Approval
from app.settings import Mode, Provider
from tests.web import send

LOOPBACK = ["127.0.0.1", "localhost", "::1"]
# The last one is what a server takes as every interface.
ANOTHER_ADDRESS = ["0.0.0.0", "::", "192.168.1.20", "127.0.0.1.example.com", ""]
CONFIRMED = {"NOMINA_ALLOW_SPEND": "1"}
KEY = "synthetic-key"


class WatchedEnvironment(dict[str, str]):
    """Notes the name of every variable that is read."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.read: list[str] = []

    def __getitem__(self, name: str) -> str:
        self.read.append(name)
        return super().__getitem__(name)

    def __contains__(self, name: object) -> bool:
        self.read.append(str(name))
        return super().__contains__(name)

    def get(self, name: str, default: Any = None) -> Any:
        self.read.append(name)
        return super().get(name, default)


@pytest.fixture
def started(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """What the server was started with, instead of a server."""
    monkeypatch.setattr("app.api.__main__.DATA_DIR", data_dir)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr("uvicorn.run", lambda app, **options: calls.append({"app": app, **options}))
    return calls


def provider_package(monkeypatch: pytest.MonkeyPatch, **credentials: str) -> list[dict[str, Any]]:
    """Replace the package of the provider. Like the real one, it accepts to have no key."""
    built: list[dict[str, Any]] = []
    found = {"api_key": None, "auth_token": None, "credentials": None, **credentials}

    def client(**options: Any) -> SimpleNamespace:
        built.append(options)
        return SimpleNamespace(**found)

    package = ModuleType("anthropic")
    monkeypatch.setattr(package, "Anthropic", client, raising=False)
    monkeypatch.setitem(sys.modules, "anthropic", package)
    return built


def test_without_options_the_demo_is_public() -> None:
    config = demo_config(local=False, live=False, host="127.0.0.1", environment=CONFIRMED)

    assert config == DemoConfig(Mode.PUBLIC, "127.0.0.1", approval=None)


def test_the_public_demo_may_listen_on_any_address() -> None:
    config = demo_config(local=False, live=False, host="0.0.0.0", environment={})

    assert config == DemoConfig(Mode.PUBLIC, "0.0.0.0", approval=None)


@pytest.mark.parametrize("host", LOOPBACK)
def test_a_local_mode_listens_on_this_machine(host: str) -> None:
    """The confirmation of the environment alone does not start real calls."""
    config = demo_config(local=True, live=False, host=host, environment=CONFIRMED)

    assert config == DemoConfig(Mode.LOCAL_REPLAY, host, approval=None)


@pytest.mark.parametrize("host", LOOPBACK)
def test_the_live_mode_needs_both_confirmations(host: str) -> None:
    config = demo_config(local=True, live=True, host=host, environment=CONFIRMED)

    assert config == DemoConfig(Mode.LOCAL_LIVE, host, Approval(Provider.ANTHROPIC, ""))


@pytest.mark.parametrize(
    "environment", [{}, {"NOMINA_ALLOW_SPEND": "0"}, {"ANTHROPIC_API_KEY": KEY}]
)
def test_the_live_mode_names_the_confirmation_that_is_missing(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigRefused) as refused:
        demo_config(local=True, live=True, host="127.0.0.1", environment=environment)

    assert str(refused.value) == "the run is not approved; missing: NOMINA_ALLOW_SPEND=1"


def test_the_public_demo_refuses_live_calls() -> None:
    with pytest.raises(ConfigRefused) as refused:
        demo_config(local=False, live=True, host="127.0.0.1", environment=CONFIRMED)

    assert str(refused.value) == "the public demo makes no real calls: --live also needs --local"


@pytest.mark.parametrize("live", [False, True], ids=["replay", "live"])
@pytest.mark.parametrize("host", ANOTHER_ADDRESS)
def test_a_local_mode_refuses_another_address_and_says_why(host: str, live: bool) -> None:
    with pytest.raises(ConfigRefused) as refused:
        demo_config(local=True, live=live, host=host, environment=CONFIRMED)

    assert str(refused.value) == (
        "a local mode accepts connections from this machine only, "
        f"on 127.0.0.1, localhost or ::1, not on {host!r}"
    )


def test_a_refused_configuration_stops_before_the_server_starts(
    started: list[dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--local", "--host", "0.0.0.0"]) == 1

    assert started == []
    assert (
        "error: a local mode accepts connections from this machine only" in capsys.readouterr().err
    )


@pytest.mark.parametrize(
    ("arguments", "confirmation", "cause"),
    [
        (["--live"], "1", "the public demo makes no real calls: --live also needs --local"),
        (["--local", "--live"], "", "the run is not approved; missing: NOMINA_ALLOW_SPEND=1"),
    ],
    ids=["public", "one confirmation"],
)
def test_live_calls_that_are_not_approved_stop_before_a_client_exists(
    arguments: list[str],
    confirmation: str,
    cause: str,
    started: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    built = provider_package(monkeypatch, api_key=KEY)
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", confirmation)

    assert main(arguments) == 1

    assert (started, built) == ([], [])
    assert capsys.readouterr().err == f"error: {cause}\n"


@pytest.mark.parametrize("credential", ["api_key", "auth_token", "credentials"])
def test_an_approved_live_mode_starts_with_its_client(
    credential: str, started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    built = provider_package(monkeypatch, **{credential: KEY})
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")

    assert main(["--local", "--live"]) == 0

    (call,) = started
    assert send(call["app"], "GET", "/api/catalog").json()["mode"] == "local_live"
    assert call["host"] == "127.0.0.1"
    # The SDK finds the key, so the code never holds it.
    assert built
    assert all(options == {"timeout": 300, "max_retries": 0} for options in built)


def test_a_live_mode_without_a_key_stops_before_the_server_starts(
    started: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The package accepts it, and would fail in the first call, after it was counted."""
    provider_package(monkeypatch)
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")

    assert main(["--local", "--live"]) == 1

    assert started == []
    assert capsys.readouterr().err == (
        "error: no credentials for the Anthropic API were found in the environment\n"
    )


def test_a_live_mode_without_the_package_of_the_provider_says_which_one(
    started: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setitem(sys.modules, "anthropic", None)  # importing it fails, installed or not
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")

    assert main(["--local", "--live"]) == 1

    assert started == []
    assert "anthropic" in capsys.readouterr().err


def test_an_error_of_the_provider_shows_its_type_and_not_the_key(
    started: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail() -> None:
        raise ValueError(f"invalid key {KEY}")

    monkeypatch.setattr("app.composition.anthropic_client", fail)
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")

    assert main(["--local", "--live"]) == 1

    assert started == []
    assert capsys.readouterr().err == "error: ValueError\n"


def test_a_damaged_ledger_stops_the_live_mode(
    started: list[dict[str, Any]],
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It must not be read as nothing spent."""
    provider_package(monkeypatch, api_key=KEY)
    damaged = shutil.copytree(data_dir, tmp_path / "damaged")
    (damaged / "recordings" / "spend-ledger.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr("app.api.__main__.DATA_DIR", damaged)
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")

    assert main(["--local", "--live"]) == 1

    assert started == []
    assert capsys.readouterr().err == "error: ValidationError\n"


@pytest.mark.parametrize("missing", ["nomina-022.pdf", "nomina-030.xml"])
def test_a_missing_file_of_a_sample_stops_before_the_server_starts(
    missing: str,
    started: list[dict[str, Any]],
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`nomina-030` is analyzed with its XML, so that file is needed too."""
    incomplete = shutil.copytree(data_dir, tmp_path / "incomplete")
    (incomplete / "corpus" / missing).unlink()
    monkeypatch.setattr("app.api.__main__.DATA_DIR", incomplete)

    assert main([]) == 1

    assert started == []
    assert capsys.readouterr().err == (
        f"error: the samples cannot be shown without these files: {missing}. "
        "To generate them, run: uv run python -m eval corpus\n"
    )


@pytest.mark.parametrize(
    ("arguments", "mode", "host", "port"),
    [
        ([], "public", "127.0.0.1", 8000),
        (["--host", "0.0.0.0"], "public", "0.0.0.0", 8000),
        (["--local"], "local_replay", "127.0.0.1", 8000),
        (["--local", "--host", "::1", "--port", "8123"], "local_replay", "::1", 8123),
    ],
)
def test_the_server_starts_in_the_mode_and_on_the_address_asked_for(
    arguments: list[str], mode: str, host: str, port: int, started: list[dict[str, Any]]
) -> None:
    assert main(arguments) == 0

    (call,) = started
    assert send(call["app"], "GET", "/api/catalog").json()["mode"] == mode
    # The access log would print the URL of each request, with its query.
    assert (call["host"], call["port"], call["access_log"]) == (host, port, False)


@pytest.mark.parametrize(
    ("arguments", "shown"),
    [([], ("public", False, False)), (["--local"], ("local_replay", True, True))],
    ids=["public", "local"],
)
def test_a_demo_without_live_calls_never_reads_the_key(
    arguments: list[str],
    shown: tuple[str, bool, bool],
    started: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment = WatchedEnvironment({**os.environ, "ANTHROPIC_API_KEY": KEY})
    monkeypatch.setattr(os, "environ", environment)

    assert main(arguments) == 0
    catalog = send(started[0]["app"], "GET", "/api/catalog").json()

    assert (catalog["mode"], catalog["upload"], catalog["free_text"]) == shown
    assert [name for name in environment.read if name.startswith(("ANTHROPIC_", "NOMINA_"))] == []
