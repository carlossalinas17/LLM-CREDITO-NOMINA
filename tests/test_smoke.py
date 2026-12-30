"""Proves the toolchain wiring: interpreter version and importable domain package."""

import importlib
import sys


def test_runs_on_python_3_12() -> None:
    assert sys.version_info[:2] == (3, 12)


def test_core_package_is_importable() -> None:
    core = importlib.import_module("app.core")

    assert core.__name__ == "app.core"
