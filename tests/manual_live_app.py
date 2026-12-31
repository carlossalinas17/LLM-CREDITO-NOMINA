"""Start the live mode on this machine without a real provider, to look at its results by hand.

`uv run python -m tests.manual_live_app` makes no real call, reads no key and changes no committed
file: the replies are written here, and the data and the ledger are a temporary copy, which is
deleted when the server stops. Only the page says that the calls are real.
"""

import argparse
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI

from app.api.app import create_app
from app.api.service import demo_service
from app.settings import Mode
from eval.corpus.pdf_layouts import render_layout_a
from eval.corpus.records import as_printed
from tests.corpus import PRINTED, copy_of_data, receipt_from_seed
from tests.live import APPROVAL, StubLocalModel, StubProvider

MARKUP = "<img src=x onerror=alert(1)>"
AMOUNT_PDF = "capacidad-2800.pdf"  # the rules compute 280,000 cents
MARKUP_PDF = "nombre-con-marcado.pdf"

_OTHER = as_printed(receipt_from_seed(2))
_RECEIPTS = {
    AMOUNT_PDF: PRINTED,
    MARKUP_PDF: replace(_OTHER, employee=replace(_OTHER.employee, name=MARKUP)),
}


@contextmanager
def live_app(directory: Path) -> Iterator[FastAPI]:
    """The app over a copy of the data in `directory`, beside the receipts that it can read."""
    data = copy_of_data(directory / "data")
    for name, receipt in _RECEIPTS.items():
        (directory / name).write_bytes(render_layout_a(receipt))
    provider, model = StubProvider(*_RECEIPTS.values()), StubLocalModel()
    with (
        patch("app.composition.anthropic_client", lambda: provider),
        patch("app.composition.embedding_model", lambda download=False: model),
    ):
        yield create_app(demo_service(data, APPROVAL), Mode.LOCAL_LIVE)


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tests.manual_live_app")
    parser.add_argument("--port", type=int, default=8001)
    port = parser.parse_args(arguments).port
    with (
        tempfile.TemporaryDirectory(prefix="nomina-demo-") as directory,
        live_app(Path(directory)) as app,
    ):
        print("No real call is made. Receipts to upload:")
        for name in _RECEIPTS:
            print(f"  {Path(directory).resolve() / name}")
        uvicorn.run(app, host="127.0.0.1", port=port, access_log=False, workers=1)


if __name__ == "__main__":
    main()
