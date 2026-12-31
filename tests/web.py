"""Send one request to an app in this process, with no server and no socket, or serve it on this
machine.

`httpx` is used directly: the test client of Starlette asks for another package, `httpx2`, and
warns that `httpx` is deprecated there.
"""

import asyncio
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Thread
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
