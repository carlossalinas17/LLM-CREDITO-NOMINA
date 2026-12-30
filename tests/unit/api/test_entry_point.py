"""The real command, in its own process on a free port of this machine."""

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Timer
from time import perf_counter
from typing import Any

import httpx
import pytest

from app.settings import DATA_DIR

RFC = "ZUQX850230AB4"  # synthetic
REPOSITORY = DATA_DIR.parents[1]
COMMAND = [sys.executable, "-m", "app.api", "--port", "0"]
# In the directory of the command, it is found before the package of the provider, installed or
# not. As the real one can do, it sets up a log when it is imported and writes each request to it.
FAKE_PROVIDER = """
import logging
from types import SimpleNamespace

logging.basicConfig(level=logging.DEBUG)


class Anthropic:
    api_key, auth_token, credentials = "synthetic-key", None, None

    def __init__(self, **options):
        self.messages = self

    def create(self, **request):
        logging.getLogger("anthropic").warning("request: %s", ascii(request))
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text='{"answer": null, "citations": []}')],
            usage=SimpleNamespace(input_tokens=900, output_tokens=30),
        )
"""


@pytest.fixture
def checkout(data_dir: Path, tmp_path: Path) -> Path:
    """The app beside data that has the corpus: git ignores it, so this checkout may not."""
    copy = tmp_path / "checkout"
    shutil.copytree(REPOSITORY / "app", copy / "app", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(data_dir, copy / "data" / "synthetic")
    return copy


@dataclass
class Demo:
    address: str
    output: str = ""  # everything it printed, known when it has stopped


@contextmanager
def serving(
    command: list[str], cwd: Path, start_within: float = 30, stop_within: float = 10
) -> Iterator[Demo]:
    """Start a server, wait until it listens, and always stop it."""
    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    )
    assert process.stdout is not None
    printed, listening = [], None
    # Reading a line waits without a limit. Without its process, the output ends.
    too_late = Timer(start_within, process.kill)
    too_late.start()
    try:
        for line in process.stdout:  # it ends if the process does
            printed.append(line)
            if listening := re.search(r"running on (http://127\.0\.0\.1:\d+)", line):
                break
        too_late.cancel()
        assert listening, "".join(printed)
        demo = Demo(listening[1])
        yield demo
    finally:
        too_late.cancel()
        try:
            process.terminate()
            rest, _ = process.communicate(timeout=stop_within)
        finally:
            process.kill()  # nothing happens if it has already stopped
            process.wait()
    demo.output = "".join(printed) + rest


def running(checkout: Path, *options: str) -> AbstractContextManager[Demo]:
    return serving([*COMMAND, *options], checkout)


# The helper itself: a failed run must not block the suite or leave a process.


class NotedProcess(subprocess.Popen[str]):
    """The one that was started last, to look at it after the helper has finished."""

    last: "NotedProcess"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        NotedProcess.last = self


class StubbornProcess(NotedProcess):
    """It does not stop when it is asked to."""

    def terminate(self) -> None:
        pass


def test_a_server_that_does_not_start_in_time_is_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "Popen", NotedProcess)
    silent = [sys.executable, "-c", "import time; print('starting', flush=True); time.sleep(20)"]
    started = perf_counter()

    with pytest.raises(AssertionError, match="starting"), serving(silent, tmp_path, start_within=2):
        pytest.fail("it never listened")

    assert perf_counter() - started < 15
    assert NotedProcess.last.poll() is not None


def test_a_server_that_does_not_stop_in_time_is_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "Popen", StubbornProcess)
    listening = "import time; print('running on http://127.0.0.1:1', flush=True); time.sleep(20)"

    with (
        pytest.raises(subprocess.TimeoutExpired),
        serving([sys.executable, "-c", listening], tmp_path, stop_within=1),
    ):
        pass

    assert NotedProcess.last.poll() is not None


# The demo.


@pytest.mark.parametrize("options", [[], ["--local"]], ids=["public", "local"])
def test_the_command_stops_when_the_corpus_was_not_generated(
    options: list[str], checkout: Path
) -> None:
    shutil.rmtree(checkout / "data" / "synthetic" / "corpus")

    stopped = subprocess.run(
        [*COMMAND, *options], cwd=checkout, capture_output=True, text=True, timeout=30
    )

    assert stopped.returncode == 1
    assert "To generate them, run: uv run python -m eval corpus" in stopped.stderr
    assert "running on" not in stopped.stderr  # the server never started


def test_the_command_logs_one_line_per_request_without_its_url(checkout: Path) -> None:
    with running(checkout) as demo:
        response = httpx.get(f"{demo.address}/api/catalog?question={RFC}")

    assert response.json()["mode"] == "public"
    assert len(re.findall(r"GET /api/catalog 200 \d+ ms", demo.output)) == 1
    assert RFC not in demo.output


def test_the_environment_does_not_choose_how_many_processes_answer(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server reads this variable, and with more than one process it refuses to start."""
    monkeypatch.setenv("WEB_CONCURRENCY", "2")

    with running(checkout) as demo:
        response = httpx.get(f"{demo.address}/api/catalog")

    assert response.json()["mode"] == "public"


def test_a_local_demo_analyzes_a_recorded_receipt_and_logs_nothing_of_it(checkout: Path) -> None:
    pdf = (checkout / "data" / "synthetic" / "corpus" / "nomina-004.pdf").read_bytes()
    broken_form = f"--b\r\nContent-Disposition {RFC}: form-data\r\n\r\n".encode()

    with running(checkout, "--local") as demo:
        url = f"{demo.address}/api/receipts/analysis"
        headers = {"X-Requested-With": "nomina-demo"}
        recorded = httpx.post(url, headers=headers, files={"pdf": (f"{RFC}.pdf", pdf)})
        headers["Content-Type"] = "multipart/form-data; boundary=b"
        invalid = httpx.post(url, headers=headers, content=broken_form)

    assert (recorded.status_code, recorded.json()["origin"]["code"]) == (200, "recorded")
    assert (invalid.status_code, invalid.json()["code"]) == (422, "invalid_request")
    lines = demo.output.splitlines()
    logged = [re.sub(r"\d+ ms$", "N ms", line) for line in lines if "/api/" in line]
    assert logged == [
        "INFO: POST /api/receipts/analysis 200 N ms",
        "INFO: POST /api/receipts/analysis 422 N ms",
    ]
    assert RFC not in demo.output
    # The parser of forms logs the characters that it did not expect.
    assert "invalid character" not in demo.output


def test_a_live_demo_asks_the_provider_and_logs_nothing_of_the_question(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The provider is a module written by this test, and the ledger is the one of the copy."""
    (checkout / "anthropic.py").write_text(FAKE_PROVIDER, encoding="utf-8")
    monkeypatch.setenv("NOMINA_ALLOW_SPEND", "1")
    question = {"question": "¿Cuál es el tope de descuento?"}  # its vector is committed

    with running(checkout, "--local", "--live") as demo:
        headers = {"X-Requested-With": "nomina-demo"}
        live = httpx.post(f"{demo.address}/api/questions/answer", headers=headers, json=question)
        listed = httpx.post(f"{demo.address}/api/questions/Q01/answer")

    assert (live.status_code, live.json()["origin"]["code"]) == (200, "live")
    assert live.json()["outcome"] == "not_in_policy"  # what this provider says, not the recording
    assert listed.json()["origin"]["code"] == "recorded"
    ledger = checkout / "data" / "synthetic" / "recordings" / "spend-ledger.json"
    calls = json.loads(ledger.read_bytes())["calls"]
    assert (len(calls), calls[-1]["settled"]) == (62, True)
    assert re.search(r"INFO: POST /api/questions/answer 200 \d+ ms", demo.output)
    assert "request:" not in demo.output
    assert "tope" not in demo.output
    assert "synthetic-key" not in demo.output
