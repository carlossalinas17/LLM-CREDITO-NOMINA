"""Extract a receipt with a model of the Anthropic API, through its Messages API.

The client is given, so this module does not import the SDK. Every call spends money, so the
extractor cannot be built without a SpendGuard.

The shapes of the request and of the response follow the documentation, and the recorded run
of 2026-12-30 confirmed them: every call was accepted. They live in `messages_request`, in
`_text_of` and in the names of the usage fields that `extract` reads.
"""

import json
import time
from collections.abc import Callable
from typing import Any, Protocol

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import ExtractionMeta, RawExtraction
from app.infrastructure.extraction_schema import (
    EXTRACTION_SCHEMA,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    parse_response,
    user_message,
)
from app.infrastructure.spend_guard import SpendGuard


class MessagesResource(Protocol):
    def create(self, **request: Any) -> Any: ...


class MessagesClient(Protocol):
    """The one operation used of the `Anthropic` client: `client.messages.create`."""

    @property
    def messages(self) -> MessagesResource: ...


def messages_request(
    document: DocumentText, model_id: str, max_output_tokens: int
) -> dict[str, Any]:
    """Ask for structured output. Sampling parameters, a forced tool and the start of an
    answer are left out: the newer models refuse them."""
    return {
        "model": model_id,
        "max_tokens": max_output_tokens,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_message(document)}],
        "output_config": {
            "effort": "low",  # copying printed values needs little thinking
            "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA},
        },
    }


def _text_of(response: Any) -> str | None:
    """Return the last text of a response that ended normally: the documented place of the JSON.

    A response that was cut, refused or did not match the schema has another stop reason.
    """
    if response.stop_reason != "end_turn":
        return None
    texts = [block.text for block in response.content if block.type == "text"]
    return (texts[-1] or None) if texts else None


class AnthropicExtractor:
    def __init__(
        self,
        client: MessagesClient,
        guard: SpendGuard,
        model_id: str,
        max_output_tokens: int,
        input_margin_tokens: int,
        clock: Callable[[], int] = time.perf_counter_ns,
    ) -> None:
        self._client = client
        self._guard = guard
        self._model_id = model_id
        self._max_output_tokens = max_output_tokens
        self._input_margin_tokens = input_margin_tokens
        self._clock = clock

    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected:
        request = messages_request(document, self._model_id, self._max_output_tokens)
        # Counted here, without a call to the service. One token has at least one byte.
        max_input_tokens = len(json.dumps(request)) + self._input_margin_tokens
        call = self._guard.reserve(self._model_id, max_input_tokens, self._max_output_tokens)
        started = self._clock()
        response = self._client.messages.create(**request)
        elapsed = self._clock() - started
        usage = response.usage
        self._guard.settle(call, usage.input_tokens, usage.output_tokens)

        meta = ExtractionMeta(
            self._model_id,
            PROMPT_VERSION,
            usage.input_tokens,
            usage.output_tokens,
            -(-elapsed // 1_000_000),  # the response has no latency; milliseconds, rounded up
        )
        text = _text_of(response)
        if text is None:
            return ExtractionRejected(RejectionCode.INCOMPLETE, meta)
        return parse_response(text, meta)
