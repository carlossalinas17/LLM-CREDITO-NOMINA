"""Command line of the evaluation.

`python -m eval corpus` generates the synthetic corpus. `python -m eval record` makes real,
billable model calls, and only when they are approved.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from app.infrastructure.spend_guard import SpendStopped
from app.settings import EXTRACTION_PROVIDER, Provider
from eval.corpus.build import DATA_DIR, DocumentFailed, build_corpus
from eval.record import record_corpus
from eval.wiring import RunNotApproved, approve

# Errors whose message was written to be shown. Any other may repeat data of a receipt.
_SHOWN = (DocumentFailed, RunNotApproved, SpendStopped)


def main(arguments: Sequence[str] | None = None, data_dir: Path = DATA_DIR) -> int:
    """Run one command and return the exit code. Every error of a command ends here."""
    options = _parser().parse_args(arguments)
    try:
        print(_run(options, data_dir))
    except Exception as error:
        shown = str(error) if isinstance(error, _SHOWN) else type(error).__name__
        print(f"error: {shown}", file=sys.stderr)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("corpus", help="generate the synthetic receipts and their manifest")
    record = commands.add_parser(
        "record",
        help="record the extraction of the corpus with real, billable calls",
        epilog="It also needs NOMINA_ALLOW_SPEND=1 and the dependencies of the live group.",
    )
    record.add_argument("--live", action="store_true", help="confirm that the calls are real")
    record.add_argument(
        "--provider",
        type=Provider,
        choices=list(Provider),
        default=EXTRACTION_PROVIDER,
        help="who answers the calls (default: %(default)s)",
    )
    record.add_argument(
        "--budget-alert",
        default="",
        metavar="NAME",
        help="name of the existing AWS budget alert; only bedrock needs it",
    )
    return parser


def _run(options: argparse.Namespace, data_dir: Path) -> str:
    if options.command == "record":
        approval = approve(options.provider, options.live, options.budget_alert, os.environ)
        recorded, kept = record_corpus(data_dir, approval)
        return f"{recorded} recorded, {kept} already recorded"
    return f"{build_corpus(data_dir)} receipts written"


if __name__ == "__main__":
    sys.exit(main())
