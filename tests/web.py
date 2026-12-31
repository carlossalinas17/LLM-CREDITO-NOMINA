"""Send one request to an app in this process, with no server and no socket, or serve it on this
machine, in this process or in its own.

`httpx` is used directly: the test client of Starlette asks for another package, `httpx2`, and
warns that `httpx` is deprecated there.
"""

import asyncio
import logging
import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Thread, Timer
from time import monotonic, sleep
from typing import Any

import httpx
import uvicorn
from starlette.types import ASGIApp


def send(app: ASGIApp, method: str, url: str, **content: Any) -> httpx.Response:
    """An error that leaves the app is raised here, so it fails the test."""

    async def request() -> httpx.Response:
        async with client_of(app) as client:
            return await client.request(method, url, **content)

    return asyncio.run(request())


def client_of(app: ASGIApp) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://demo")


@contextmanager
def served(app: ASGIApp, access_log: bool) -> Iterator[str]:
    """Run uvicorn on a free port of the loopback address, in a thread that ends with the test."""
    names = ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")
    before = {name: vars(logging.getLogger(name)).copy() for name in names}
    server = uvicorn.Server(uvicorn.Config(app, "127.0.0.1", 0, access_log=access_log))
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 10
        while not server.started:
            assert thread.is_alive() and monotonic() < deadline, "the server did not start"
            sleep(0.01)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(10)
        # uvicorn configures its loggers for the whole process, with the stderr of this test.
        for name, attributes in before.items():
            vars(logging.getLogger(name)).update(attributes)
    assert not thread.is_alive()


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
