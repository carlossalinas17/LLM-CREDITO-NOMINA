"""How the demo starts: public unless a local mode is asked for, and a local mode stays here."""

import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from app.api.__main__ import main
from app.api.config import ConfigRefused, DemoConfig, demo_config
from app.settings import Mode
from tests.web import send

LOOPBACK = ["127.0.0.1", "localhost", "::1"]
# The last one is what a server takes as every interface.
ANOTHER_ADDRESS = ["0.0.0.0", "::", "192.168.1.20", "127.0.0.1.example.com", ""]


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


def test_without_options_the_demo_is_public() -> None:
    assert demo_config(local=False, host="127.0.0.1") == DemoConfig(Mode.PUBLIC, "127.0.0.1")


def test_the_public_demo_may_listen_on_any_address() -> None:
    assert demo_config(local=False, host="0.0.0.0") == DemoConfig(Mode.PUBLIC, "0.0.0.0")


@pytest.mark.parametrize("host", LOOPBACK)
def test_a_local_mode_listens_on_this_machine(host: str) -> None:
    assert demo_config(local=True, host=host) == DemoConfig(Mode.LOCAL_REPLAY, host)


@pytest.mark.parametrize("host", ANOTHER_ADDRESS)
def test_a_local_mode_refuses_another_address_and_says_why(host: str) -> None:
    with pytest.raises(ConfigRefused) as refused:
        demo_config(local=True, host=host)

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


def test_the_public_demo_never_reads_the_key(
    started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    environment = WatchedEnvironment({**os.environ, "ANTHROPIC_API_KEY": "synthetic"})
    monkeypatch.setattr(os, "environ", environment)

    assert main([]) == 0
    catalog = send(started[0]["app"], "GET", "/api/catalog").json()

    assert (catalog["mode"], catalog["upload"], catalog["free_text"]) == ("public", False, False)
    assert [name for name in environment.read if name.startswith(("ANTHROPIC_", "NOMINA_"))] == []
