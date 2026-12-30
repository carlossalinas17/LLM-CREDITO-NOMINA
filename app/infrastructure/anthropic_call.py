"""Make one paid call to the Messages API of Anthropic, counted before and after it is made.

The client is given, so this module does not import the SDK. Every call spends money, so none
can be made without a SpendGuard.

The shape of the response follows the documentation, and the recorded run of 2026-12-30
confirmed it. It lives in `_text_of` and in the names of the usage fields that `paid_call` reads.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from app.infrastructure.spend_guard import SpendGuard


class MessagesResource(Protocol):
    def create(self, **request: Any) -> Any: ...


class MessagesClient(Protocol):
    """The one operation used of the `Anthropic` client: `client.messages.create`."""

    @property
    def messages(self) -> MessagesResource: ...


@dataclass(frozen=True, slots=True)
class CompletedCall:
    """What came back. Without a text, the response was cut, refused or empty."""

    text: str | None
    input_tokens: int
    output_tokens: int
    latency_ms: int


def _text_of(response: Any) -> str | None:
    """Return the last text of a response that ended normally: the documented place of the JSON.

    A response that was cut, refused or did not match the schema has another stop reason.
    """
    if response.stop_reason != "end_turn":
        return None
    texts = [block.text for block in response.content if block.type == "text"]
    return (texts[-1] or None) if texts else None


def paid_call(
    client: MessagesClient,
    guard: SpendGuard,
    request: dict[str, Any],
    input_margin_tokens: int,
    clock: Callable[[], int] = time.perf_counter_ns,
) -> CompletedCall:
    """Send the request once. A call that raises stays in the ledger at its worst case."""
    # Counted here, without a call to the service. One token has at least one byte.
    max_input_tokens = len(json.dumps(request)) + input_margin_tokens
    call = guard.reserve(request["model"], max_input_tokens, request["max_tokens"])
    started = clock()
    response = client.messages.create(**request)
    elapsed = clock() - started
    usage = response.usage
    guard.settle(call, usage.input_tokens, usage.output_tokens)
    return CompletedCall(
        _text_of(response),
        usage.input_tokens,
        usage.output_tokens,
        -(-elapsed // 1_000_000),  # the response has no latency; milliseconds, rounded up
    )
