"""Use the page as a viewer would, with its real script and a real server on this machine.

Node runs the script over a page that has only what it uses (`browser.mjs`). Without Node nothing
else checks what the page shows, so in CI that is a failure and not a skipped test.
"""

import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from tests.web import served

BROWSER = Path(__file__).with_name("browser.mjs")


def find_node(which: Callable[[str], str | None]) -> str:
    """Return the path of Node, or stop the test that needs it."""
    node = which("node")
    if node is None:
        reason = "Node is not installed, so what the page shows is not checked"
        if os.environ.get("CI"):
            pytest.fail(reason)
        pytest.skip(reason)
    return node


def visit(app: FastAPI, *steps: dict[str, Any]) -> dict[str, Any]:
    """Open the page and do each step. It returns what was shown, and every request."""
    node = find_node(shutil.which)
    with served(app, access_log=False) as address:
        finished = subprocess.run(
            [node, str(BROWSER), address],
            input=json.dumps(steps),
            capture_output=True,
            encoding="utf-8",
            timeout=60,
        )
    assert finished.returncode == 0, finished.stderr
    visited: dict[str, Any] = json.loads(finished.stdout)
    return visited
