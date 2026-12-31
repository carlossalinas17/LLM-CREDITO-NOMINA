"""The live mode without a real provider: who stands in for it, and for the local model."""

import json
from collections.abc import Iterator, Sequence
from types import SimpleNamespace
from typing import Any

from app.composition import approve, load_policy
from app.infrastructure.answer_schema import SYSTEM_PROMPT as ANSWER_PROMPT
from app.settings import DATA_DIR, EMBEDDING_DIMENSIONS, Provider
from eval.corpus.records import PrintedReceipt
from tests.corpus import extraction_of
from tests.fakes import StubEmbeddingModel, StubMessagesClient, text_block
from tests.receipts import response_of

# The confirmation is only in this mapping, never in the environment of the process.
APPROVAL = approve(Provider.ANTHROPIC, True, "", {"NOMINA_ALLOW_SPEND": "1"})
QUOTE = " ".join(load_policy(DATA_DIR)[7].text.split()[:6])
ANSWER = "Hay un tope de descuento."


class StubProvider(StubMessagesClient):
    """Reads each of its receipts without an error, and gives the same answer to any question."""

    def __init__(self, *receipts: PrintedReceipt) -> None:
        super().__init__()
        self._receipts = {receipt.employee.rfc: receipt for receipt in receipts}

    def create(self, **request: Any) -> SimpleNamespace:
        response = super().create(**request)
        if request["system"] == ANSWER_PROMPT:
            reply = {"answer": ANSWER, "citations": [{"passage_id": "8", "quote": QUOTE}]}
        else:
            sent = str(request["messages"])
            (receipt,) = [found for rfc, found in self._receipts.items() if rfc in sent]
            reply = response_of(extraction_of(receipt))
        return SimpleNamespace(
            content=[text_block(json.dumps(reply))],
            stop_reason=response.stop_reason,
            usage=response.usage,
        )


class StubLocalModel(StubEmbeddingModel):
    """Its vectors have the length of the committed ones."""

    def embed(self, documents: Sequence[str]) -> Iterator[Sequence[float]]:
        for vector in super().embed(documents):
            yield [*vector, *[0.0] * (EMBEDDING_DIMENSIONS - len(vector))]
