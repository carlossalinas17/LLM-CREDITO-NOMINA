"""Send one request to an app in this process, with no server and no socket.

`httpx` is used directly: the test client of Starlette asks for another package, `httpx2`, and
warns that `httpx` is deprecated there.
"""

import asyncio
from typing import Any

import httpx
from starlette.types import ASGIApp


def send(app: ASGIApp, method: str, url: str, **content: Any) -> httpx.Response:
    """An error that leaves the app is raised here, so it fails the test."""

    async def request() -> httpx.Response:
        async with client_of(app) as client:
            return await client.request(method, url, **content)

    return asyncio.run(request())


def client_of(app: ASGIApp) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://demo")
