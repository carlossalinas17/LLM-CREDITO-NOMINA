"""Gitflow guard for pull requests: only release/* and hotfix/* may target main.

Refs arrive as data in the BASE_REF and HEAD_REF environment variables. The head
ref is chosen by whoever opens the pull request, so it is only compared, never run.
"""

import os
import re
import sys

_MAIN_HEADS = re.compile(r"(release|hotfix)/.+")


def is_allowed(base: str, head: str) -> bool:
    """Tell whether a pull request from head may target base; deny by default."""
    if base == "develop":
        return True
    if base == "main":
        return _MAIN_HEADS.fullmatch(head) is not None
    return False


def main() -> int:
    """Check the refs in the environment and return the process exit code."""
    base = os.environ.get("BASE_REF", "")
    head = os.environ.get("HEAD_REF", "")
    allowed = is_allowed(base, head)
    verdict = "allowed" if allowed else "denied"
    print(f"Pull request from {head!r} to {base!r}: {verdict}")
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.exit(main())
