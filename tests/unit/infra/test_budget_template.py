"""Budget template: the cost alert that must exist before any other AWS resource.

Text checks only: the project has no YAML library in its default groups yet.
"""

import re
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parents[3] / "infra" / "budget.yaml"

EMAIL_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


@pytest.fixture(scope="module")
def raw() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def template(raw: str) -> str:
    """The template without its comments, so that no check passes on a comment."""
    return re.sub(r"(?m)(^|\s)#.*$", "", raw)


def values(template: str, key: str) -> list[str]:
    """Every scalar written for a key, in order."""
    return re.findall(rf"(?m)^[ -]*{key}:[ ]+(.+?)\s*$", template)


def block(template: str, key: str) -> str:
    """The lines nested under a key: those indented more than it."""
    found = re.search(rf"(?m)^( *){key}:[ ]*\n((?:\1 +.*\n|[ ]*\n)+)", template)
    assert found is not None, f"no block {key}"
    return found.group(2)


def test_the_budget_is_three_dollars_of_cost_a_month(template: str) -> None:
    limit = block(template, "BudgetLimit")

    assert values(template, "BudgetType") == ["COST"]
    assert values(template, "TimeUnit") == ["MONTHLY"]
    assert values(limit, "Amount") == ["3"]
    assert values(limit, "Unit") == ["USD"]


def test_the_alert_is_sent_when_the_actual_cost_passes_the_whole_budget(template: str) -> None:
    notification = block(template, "NotificationsWithSubscribers")

    assert values(notification, "NotificationType") == ["ACTUAL"]
    assert values(notification, "ComparisonOperator") == ["GREATER_THAN"]
    assert values(notification, "Threshold") == ["100"]
    assert values(notification, "ThresholdType") == ["PERCENTAGE"]


def test_the_only_recipient_is_the_address_given_as_a_parameter(template: str) -> None:
    notification = block(template, "NotificationsWithSubscribers")

    assert values(notification, "SubscriptionType") == ["EMAIL"]
    assert values(notification, "Address") == ["!Ref AlertEmail"]


def test_the_address_is_a_parameter_without_a_default(template: str) -> None:
    parameter = block(block(template, "Parameters"), "AlertEmail")

    assert values(parameter, "Type") == ["String"]
    assert "Default" not in parameter


def test_the_template_creates_nothing_but_the_budget(template: str) -> None:
    assert values(block(template, "Resources"), "Type") == ["AWS::Budgets::Budget"]


def test_no_address_or_account_number_is_committed(raw: str) -> None:
    assert "AlertEmail" in raw
    assert EMAIL_ADDRESS.search(raw) is None
    assert re.search(r"\d{12}", raw) is None
