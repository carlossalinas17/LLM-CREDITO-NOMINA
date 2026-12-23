"""Extract a receipt with a model on Amazon Bedrock, through its Converse API.

The client is given, so this module imports no AWS package. Every call spends money, so the
extractor cannot be built without a SpendGuard.

The shapes of the request and of the response follow the documentation. No real call has
confirmed them yet. What such a call may correct is in `converse_request`, in `_text_of` and in
the names of the usage and latency fields that `extract` reads.
"""

import json
from collections.abc import Mapping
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


class ConverseClient(Protocol):
    """The one operation used of the `bedrock-runtime` client of boto3."""

    def converse(self, **request: Any) -> Mapping[str, Any]: ...


def converse_request(
    document: DocumentText, model_id: str, max_output_tokens: int
) -> dict[str, Any]:
    """Ask for structured output. Sampling parameters and a forced tool are left out:
    the newer models refuse them."""
    return {
        "modelId": model_id,
        "system": [{"text": SYSTEM_PROMPT}],
        "messages": [{"role": "user", "content": [{"text": user_message(document)}]}],
        "inferenceConfig": {"maxTokens": max_output_tokens},
        "outputConfig": {
            "textFormat": {
                "type": "json_schema",
                "structure": {
                    "jsonSchema": {
                        "name": "payroll_receipt",
                        "schema": json.dumps(EXTRACTION_SCHEMA),
                    }
                },
            }
        },
    }


def _text_of(response: Mapping[str, Any]) -> str | None:
    """Return the text of a response that ended normally, without the thinking blocks."""
    if response["stopReason"] != "end_turn":
        return None
    blocks = response["output"]["message"]["content"]
    return "".join(block["text"] for block in blocks if "text" in block) or None


class BedrockExtractor:
    def __init__(
        self,
        client: ConverseClient,
        guard: SpendGuard,
        model_id: str,
        max_output_tokens: int,
        input_margin_tokens: int,
    ) -> None:
        self._client = client
        self._guard = guard
        self._model_id = model_id
        self._max_output_tokens = max_output_tokens
        self._input_margin_tokens = input_margin_tokens

    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected:
        request = converse_request(document, self._model_id, self._max_output_tokens)
        # The service cannot count tokens beforehand. One token has at least one byte.
        max_input_tokens = len(json.dumps(request)) + self._input_margin_tokens
        call = self._guard.reserve(self._model_id, max_input_tokens, self._max_output_tokens)
        response = self._client.converse(**request)
        usage = response["usage"]
        self._guard.settle(call, usage["inputTokens"], usage["outputTokens"])

        meta = ExtractionMeta(
            self._model_id,
            PROMPT_VERSION,
            usage["inputTokens"],
            usage["outputTokens"],
            response["metrics"]["latencyMs"],
        )
        text = _text_of(response)
        if text is None:
            return ExtractionRejected(RejectionCode.INCOMPLETE, meta)
        return parse_response(text, meta)
