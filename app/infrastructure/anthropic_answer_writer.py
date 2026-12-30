"""Write the answer to a policy question with a model of the Anthropic API.

Every call spends money, so the writer cannot be built without a SpendGuard. The request has the
shape that the recorded extraction run confirmed. It lives in `answer_request`.
"""

import time
from collections.abc import Callable, Sequence
from typing import Any

from app.core.policy_answer import AnswerDraft
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.answer_schema import (
    ANSWER_PROMPT_VERSION,
    ANSWER_SCHEMA,
    EFFORT,
    SYSTEM_PROMPT,
    parse_answer,
    user_message,
)
from app.infrastructure.anthropic_call import MessagesClient, paid_call
from app.infrastructure.spend_guard import SpendGuard


def answer_request(
    question: str, passages: Sequence[Passage], model_id: str, max_output_tokens: int
) -> dict[str, Any]:
    """Ask for structured output. Sampling parameters, a forced tool and the start of an
    answer are left out: the newer models refuse them."""
    return {
        "model": model_id,
        "max_tokens": max_output_tokens,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_message(question, passages)}],
        "output_config": {
            "effort": EFFORT,
            "format": {"type": "json_schema", "schema": ANSWER_SCHEMA},
        },
    }


class AnthropicAnswerWriter:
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

    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft | AnswerRejected:
        request = answer_request(question, passages, self._model_id, self._max_output_tokens)
        call = paid_call(self._client, self._guard, request, self._input_margin_tokens, self._clock)
        meta = ExtractionMeta(
            self._model_id,
            ANSWER_PROMPT_VERSION,
            call.input_tokens,
            call.output_tokens,
            call.latency_ms,
        )
        if call.text is None:
            return AnswerRejected(RejectionCode.INCOMPLETE, meta)
        return parse_answer(call.text, meta)
