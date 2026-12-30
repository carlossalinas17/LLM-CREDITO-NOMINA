"""Dependency direction (D1): `eval` imports `app`, and `app` never imports `eval`."""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).parents[2] / "app"


def imported_modules(source: str) -> list[str]:
    """List the imported modules, wherever the import is written."""
    imported: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imported.append(node.module or "")
    return imported


def imported_packages(source: str) -> set[str]:
    return {name.split(".")[0] for name in imported_modules(source)}


def evaluation_imports(source: str) -> list[str]:
    """List the imported modules that belong to the evaluation."""
    return [name for name in imported_modules(source) if name.split(".")[0] == "eval"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import eval", ["eval"]),
        ("import json, eval.wiring as wiring", ["eval.wiring"]),
        ("from eval import wiring", ["eval"]),
        ("from eval.policy_questions import load_policy", ["eval.policy_questions"]),
        ("def load():\n    from eval.wiring import vector_store", ["eval.wiring"]),
    ],
)
def test_checker_flags_an_import_of_the_evaluation(source: str, expected: list[str]) -> None:
    assert evaluation_imports(source) == expected


def test_checker_accepts_the_app_and_names_that_only_look_like_the_evaluation() -> None:
    source = "import evaluation\nfrom app.core.money import Money\nfrom . import eval\n"

    assert evaluation_imports(source) == []


def test_no_module_of_the_app_imports_the_evaluation() -> None:
    modules = sorted(APP.rglob("*.py"))
    assert APP / "composition.py" in modules  # the module that was part of the evaluation

    violations = {
        module.relative_to(APP).as_posix(): found
        for module in modules
        if (found := evaluation_imports(module.read_text(encoding="utf-8")))
    }

    assert violations == {}


def test_the_service_of_the_demo_does_not_depend_on_the_web_framework() -> None:
    """It is tested without HTTP (D5)."""
    source = (APP / "api" / "service.py").read_text(encoding="utf-8")

    packages = imported_packages(source)
    assert "app" in packages
    assert not packages & {"fastapi", "starlette", "uvicorn"}
