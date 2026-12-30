"""Branch policy: only release/* and hotfix/* may target main."""

import pytest

from tools.branch_policy import is_allowed, main


@pytest.mark.parametrize("head", ["release/0.1.0", "hotfix/0.1.1"])
def test_release_and_hotfix_may_target_main(head: str) -> None:
    assert is_allowed("main", head) is True


@pytest.mark.parametrize(
    "head",
    [
        "feat/money",
        "fix/rounding",
        "develop",
        "xrelease/1",
        "feat/release/1",
        "release",
        "release/",
        "Release/1",
        "",
    ],
)
def test_any_other_head_is_denied_on_main(head: str) -> None:
    assert is_allowed("main", head) is False


@pytest.mark.parametrize("head", ["feat/money", "release/0.1.0", "main", "anything"])
def test_any_head_may_target_develop(head: str) -> None:
    assert is_allowed("develop", head) is True


@pytest.mark.parametrize("base", ["", "feat/money", "maintenance"])
def test_unknown_base_is_denied(base: str) -> None:
    assert is_allowed(base, "release/0.1.0") is False


def test_shell_syntax_in_the_head_ref_stays_text(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BASE_REF", "main")
    monkeypatch.setenv("HEAD_REF", "release/$(id)")

    assert main() == 0
    assert "release/$(id)" in capsys.readouterr().out


def test_command_fails_when_a_feature_targets_main(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BASE_REF", "main")
    monkeypatch.setenv("HEAD_REF", "feat/money")

    assert main() == 1
    assert "denied" in capsys.readouterr().out


def test_command_fails_when_the_refs_are_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BASE_REF", raising=False)
    monkeypatch.delenv("HEAD_REF", raising=False)

    assert main() == 1
