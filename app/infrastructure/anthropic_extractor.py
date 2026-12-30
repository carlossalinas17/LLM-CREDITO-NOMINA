"""Extract a receipt with a model of the Anthropic API, through its Messages API.

Every call spends money, so the extractor cannot be built without a SpendGuard. The call itself
is `paid_call`, shared by every use of this API.

The shape of the request follows the documentation, and the recorded run of 2026-12-30
confirmed it: every call was accepted. It lives in `messages_request`.
"""

import time
from collections.abc import Callable
from typing import Any

from app.core.document import DocumentText
from app.core.ports import ExtractionRejected, RejectionCode
from app.core.receipt import ExtractionMeta, RawExtraction
from app.infrastructure.anthropic_call import MessagesClient as MessagesClient  # re-exported
from app.infrastructure.anthropic_call import paid_call
from app.infrastructure.extraction_schema import (
    EXTRACTION_SCHEMA,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    parse_response,
    user_message,
)
from app.infrastructure.spend_guard import SpendGuard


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
        call = paid_call(self._client, self._guard, request, self._input_margin_tokens, self._clock)
        meta = ExtractionMeta(
            self._model_id,
            PROMPT_VERSION,
            call.input_tokens,
            call.output_tokens,
            call.latency_ms,
        )
        if call.text is None:
            return ExtractionRejected(RejectionCode.INCOMPLETE, meta)
        return parse_response(call.text, meta)
