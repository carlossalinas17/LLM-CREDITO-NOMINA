"""Every test of the API runs without credentials and without a network."""

import logging
import os
import shutil
import socket
from pathlib import Path
from typing import Any

import pytest

from app.settings import DATA_DIR
from eval.corpus.build import build_corpus


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The committed data beside samples rendered now: git ignores the files of the corpus."""
    copy = tmp_path_factory.mktemp("demo") / "synthetic"
    shutil.copytree(DATA_DIR, copy, ignore=shutil.ignore_patterns("corpus"))
    build_corpus(copy)
    return copy


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove what a provider could use, and refuse any connection to another machine."""
    for name in list(os.environ):
        if name.startswith(("AWS_", "ANTHROPIC_", "NOMINA_")):
            monkeypatch.delenv(name)

    connect, look_up = socket.socket.connect, socket.getaddrinfo

    def connect_here(self: socket.socket, address: Any) -> None:
        _refuse_another_machine(address[0])
        connect(self, address)

    def look_up_here(host: Any, *args: Any, **kwargs: Any) -> Any:
        _refuse_another_machine(host)
        return look_up(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect_here)
    monkeypatch.setattr(socket, "getaddrinfo", look_up_here)


def _refuse_another_machine(host: str | bytes | None) -> None:
    if host not in ("127.0.0.1", b"127.0.0.1"):
        # Not an Exception, so the code under test cannot catch it by accident.
        pytest.fail("a connection to another machine was attempted")


@pytest.fixture
def logs(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """Every log line of the app. The client of the tests logs its URLs, so it is left out."""
    caplog.set_level(logging.WARNING, logger="httpx")
    caplog.set_level(logging.DEBUG)  # last: each call sets the level of what is captured too
    return caplog
