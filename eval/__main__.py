"""Command line of the evaluation.

`python -m eval corpus` generates the synthetic corpus. `python -m eval run` replays the
recordings of the receipts and of the policy questions, and writes the results of the README.
`python -m eval record` makes real, billable model calls for the receipts or, with `--target`, for
the policy questions, and only when they are approved. `python -m eval embed` runs the local
embedding model, which is free, and writes the vectors of the policy and its questions.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

from app.infrastructure.spend_guard import SpendStopped
from app.settings import EXTRACTION_PROVIDER, Provider
from eval.corpus.build import DATA_DIR, DocumentFailed, build_corpus
from eval.policy_questions import QuestionFailed
from eval.policy_vectors import VectorFailed, write_vectors
from eval.publish import publish_results
from eval.record import record_corpus
from eval.record_policy import record_questions
from eval.table import ResultsNotPublished
from eval.wiring import NoAnswerWriter, RunNotApproved, approve, local_embedder, vector_store

README = DATA_DIR.parents[1] / "README.md"

# Errors whose message was written to be shown. Any other may repeat data of a receipt or the text
# of a question.
_SHOWN = (
    DocumentFailed,
    NoAnswerWriter,
    QuestionFailed,
    ResultsNotPublished,
    RunNotApproved,
    SpendStopped,
    VectorFailed,
)


class Target(StrEnum):
    """What a real run asks about."""

    RECEIPTS = "receipts"
    POLICY = "policy"
    POLICY_TRIALS = "policy-trials"


def main(
    arguments: Sequence[str] | None = None, data_dir: Path = DATA_DIR, readme: Path = README
) -> int:
    """Run one command and return the exit code. Every error of a command ends here."""
    options = _parser().parse_args(arguments)
    try:
        print(_run(options, data_dir, readme))
    except Exception as error:
        shown = str(error) if isinstance(error, _SHOWN) else type(error).__name__
        print(f"error: {shown}", file=sys.stderr)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("corpus", help="generate the synthetic receipts and their manifest")
    run = commands.add_parser(
        "run", help="replay the receipts and the policy questions and write the README results"
    )
    run.add_argument(
        "--check",
        action="store_true",
        help="write nothing and fail when the results are stale or a recording is unused",
    )
    record = commands.add_parser(
        "record",
        help="record the receipts or the policy questions with real, billable calls",
        epilog="It also needs NOMINA_ALLOW_SPEND=1 and the dependencies of the live group.",
    )
    record.add_argument("--live", action="store_true", help="confirm that the calls are real")
    record.add_argument(
        "--target",
        type=Target,
        choices=list(Target),
        default=Target.RECEIPTS,
        help="the receipts, the frozen policy questions or the trial ones (default: %(default)s)",
    )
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
    commands.add_parser(
        "embed",
        help="write the vectors of the policy and its questions with the local, free model",
        epilog="It needs the dependencies of the embed group. The first run downloads the model.",
    )
    return parser


def _run(options: argparse.Namespace, data_dir: Path, readme: Path) -> str:
    if options.command == "run":
        receipts, questions = publish_results(data_dir, readme, options.check)
        return (
            f"{receipts} receipts and {questions} questions measured, "
            f"the results of {readme.name} are up to date"
        )
    if options.command == "record":
        approval = approve(options.provider, options.live, options.budget_alert, os.environ)
        if options.target is Target.RECEIPTS:
            recorded, kept = record_corpus(data_dir, approval)
        else:
            trials = options.target is Target.POLICY_TRIALS
            recorded, kept = record_questions(data_dir, approval, trials)
        return f"{recorded} recorded, {kept} already recorded"
    if options.command == "embed":
        embedder = local_embedder(download=True)
        embedded, kept = write_vectors(data_dir, vector_store(data_dir), embedder)
        return f"{embedded} vectors embedded, {kept} kept"
    return f"{build_corpus(data_dir)} receipts written"


if __name__ == "__main__":
    sys.exit(main())
