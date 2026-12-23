"""Command line of the evaluation: `python -m eval corpus` generates the synthetic corpus."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from eval.corpus.build import DATA_DIR, DocumentFailed, build_corpus


def main(arguments: Sequence[str] | None = None, data_dir: Path = DATA_DIR) -> int:
    """Run one command and return the exit code. Every error of a command ends here."""
    parser = argparse.ArgumentParser(prog="python -m eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("corpus", help="generate the synthetic receipts and their manifest")
    parser.parse_args(arguments)
    try:
        print(f"{build_corpus(data_dir)} receipts written")
    except Exception as error:
        # Never the message of the error: it may repeat data of a receipt.
        shown = str(error) if isinstance(error, DocumentFailed) else type(error).__name__
        print(f"error: {shown}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
