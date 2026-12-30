"""Core boundary (D11): app/core imports only the standard library and app.core."""

import ast
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).parents[2] / "app" / "core"


def forbidden_imports(source: str) -> list[str]:
    """List the imported modules that app/core may not depend on.

    Relative imports are reported too: the core uses absolute imports, which keeps
    the boundary readable from the import line alone.
    """
    imported: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append("." * node.level + (node.module or ""))
    return [name for name in imported if not _is_permitted(name)]


def _is_permitted(module: str) -> bool:
    in_core = module == "app.core" or module.startswith("app.core.")
    return in_core or module.split(".")[0] in sys.stdlib_module_names


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import boto3", ["boto3"]),
        ("import json, pydantic.fields", ["pydantic.fields"]),
        ("from fastapi import APIRouter", ["fastapi"]),
        ("from app.infrastructure import store", ["app.infrastructure"]),
        ("from app import settings", ["app"]),
        ("import app.corex", ["app.corex"]),
        ("from . import money", ["."]),
        ("def load():\n    import boto3", ["boto3"]),
    ],
)
def test_checker_flags_a_forbidden_import(source: str, expected: list[str]) -> None:
    assert forbidden_imports(source) == expected


def test_checker_accepts_the_standard_library_and_core() -> None:
    source = "import json\nfrom collections.abc import Sequence\nfrom app.core.money import Money\n"

    assert forbidden_imports(source) == []


def test_core_modules_respect_the_boundary() -> None:
    modules = sorted(CORE.rglob("*.py"))
    assert CORE / "__init__.py" in modules

    violations = {
        str(module.relative_to(CORE)): found
        for module in modules
        if (found := forbidden_imports(module.read_text(encoding="utf-8")))
    }

    assert violations == {}
