"""Without Node nothing checks what the page shows, and CI must not pass that way."""

import pytest

from tests.page import find_node


@pytest.mark.parametrize(
    ("ci", "outcome"),
    [("true", pytest.fail.Exception), ("", pytest.skip.Exception), (None, pytest.skip.Exception)],
)
def test_a_missing_node_fails_in_ci_and_skips_here(
    ci: str | None, outcome: type[BaseException], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CI", raising=False)
    if ci is not None:
        monkeypatch.setenv("CI", ci)

    # Both are caught: a skip that got out would skip this test too, and hide the error.
    with pytest.raises((pytest.fail.Exception, pytest.skip.Exception)) as stopped:
        find_node(lambda _: None)

    assert stopped.type is outcome
    assert "what the page shows is not checked" in str(stopped.value)


def test_the_node_that_is_found_is_used() -> None:
    assert find_node({"node": "/opt/node"}.get) == "/opt/node"
