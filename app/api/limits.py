"""How much of a request is read, whatever it says about its own size."""

from collections.abc import Mapping

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodyLimit:
    """Count the bytes of a body as the app reads them, and stop past the limit of its path.

    The option of the framework, `max_body_size`, is not enough: it refuses a request for the
    length that it declares, and its answer is a plain text, without a code.
    """

    def __init__(self, app: ASGIApp, default: int, by_path: Mapping[str, int]) -> None:
        self._app = app
        self._default = default
        self._by_path = by_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        left = self._by_path.get(scope["path"], self._default)

        async def receive_and_count() -> Message:
            nonlocal left
            message = await receive()
            left -= len(message.get("body", b""))
            if left < 0:
                # The framework lets this error through to its handler while it reads a body.
                raise HTTPException(413)
            return message

        await self._app(scope, receive_and_count, send)
