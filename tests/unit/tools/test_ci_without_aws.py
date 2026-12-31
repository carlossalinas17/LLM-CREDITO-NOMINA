"""CI needs no AWS account: S1 to S4 pass without a credential and without the deployment."""

import re
from pathlib import Path

import pytest

CI = Path(__file__).parents[3] / ".github" / "workflows" / "ci.yml"


# Each one is found in one line, so a value in the line below its key is found too.
_AWS = re.compile(
    r"""
    aws-actions/                          # an action of AWS
    | \bAWS_[A-Z]                         # a credential or a setting of AWS
    | \bsecrets\b                         # any secret, or all of them: none is needed
    | id-token(?!["']?\s*:\s*["']?none\b)  # a token that AWS can exchange for a role
    | \bwrite-all\b                       # every permission, and that token with them
    | (?<![\w.-])(?-i:aws)["']?\s         # the command line of AWS, after any other command
    """,
    re.IGNORECASE | re.VERBOSE,
)
_OTHER_WORKFLOW = re.compile(r"""(^|\buses["']?\s*:)\s*["']?[^\s"']+/\.github/workflows/""")


def aws_uses(workflow: str) -> list[str]:
    """List the lines that give a workflow access to AWS or to a secret, comments aside. A call to
    another workflow is in the list too, because what that one does is not in this file."""
    lines = [re.sub(r"(^|\s)#.*$", "", line).strip() for line in workflow.splitlines()]
    found = [line for line in lines if _AWS.search(line)]
    return found + [f"not checkable: {line}" for line in lines if _OTHER_WORKFLOW.search(line)]


@pytest.mark.parametrize(
    "line",
    [
        "      - uses: aws-actions/configure-aws-credentials@0123abc # v9",
        "      - uses: 'AWS-Actions/amazon-ecr-login@v9'",
        "  id-token: write",
        "  'id-token' :  \"write\"",
        "permissions: {contents: read, id-token: write}",
        "permissions: write-all",
        "          KEY: ${{ secrets.AWS_DEPLOY_ROLE_ARN }}",
        "          KEY: ${{ secrets['ANY'] }}",
        "    secrets: inherit",
        "          AWS_ACCESS_KEY_ID: anything",
        "        run: aws sts get-caller-identity",
        "          aws lambda update-function-code",
        "          KEYS: ${{ toJSON(secrets) }}",
        "permissions:\n  write-all",
        "permissions: # of the token\n\n  'write-all'",
        "  id-token:\n    write",
        "  id-token: >-\n    write",
        "        run: uv run aws sts get-caller-identity",
        "        run: sudo aws s3 ls",
        "          ACCOUNT=$(aws sts get-caller-identity)",
        '        run: "aws s3 ls"',
        "        run: /usr/local/bin/aws s3 ls",
    ],
)
def test_checker_finds_an_access_to_aws(line: str) -> None:
    workflow = f"name: CI\n{line}\n"

    (found,) = aws_uses(workflow)
    assert found in line


@pytest.mark.parametrize(
    "line",
    [
        "    uses: ./.github/workflows/deploy.yml",
        "    uses: owner/repo/.github/workflows/deploy.yml@0123abc",
        "    'uses' : \"./.github/workflows/deploy.yml\"",
        "    uses:\n      ./.github/workflows/deploy.yml",
    ],
)
def test_checker_does_not_accept_a_call_to_another_workflow(line: str) -> None:
    """What the other file does cannot be seen here."""
    (found,) = aws_uses(f"jobs:\n  deploy:\n{line}\n")

    assert found.startswith("not checkable: ")
    assert found.removeprefix("not checkable: ") in line


def test_checker_accepts_other_actions_permissions_and_comments() -> None:
    workflow = """\
# No secrets.AWS_KEY and no id-token: write.
permissions:
  contents: read
  id-token: none
jobs:
  quality:
    steps:
      - uses: actions/checkout@0123abc # not aws-actions/anything
      - name: No AWS account is needed
      - run: uv run pytest tests/unit/tools/test_ci_without_aws.py
      - run: python3 tools/check.py .github/workflows/ci.yml
"""

    assert aws_uses(workflow) == []


def test_ci_runs_without_aws() -> None:
    workflow = CI.read_text(encoding="utf-8")

    assert "uv run --no-sync pytest" in workflow
    assert aws_uses(workflow) == []
