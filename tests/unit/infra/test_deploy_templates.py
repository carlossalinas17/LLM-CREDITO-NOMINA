"""The templates of the deployment: a limited public endpoint, and roles that allow no more.

`infra/bootstrap.yaml` is created before the first image exists, and `infra/app.yaml` after it. AWS
checks neither of them here: these tests read what the files say.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from tools.secret_scan import keys_in

INFRA = Path(__file__).parents[3] / "infra"
TEMPLATES = ("bootstrap.yaml", "app.yaml")

FUNCTION_ARN = {
    "Fn::Sub": "arn:${AWS::Partition}:lambda:${AWS::Region}:${AWS::AccountId}"
    ":function:${FunctionName}"
}


class _TemplateLoader(yaml.SafeLoader):
    """Reads the short tags of CloudFormation as their long form: `!Ref A` as `{"Ref": "A"}`."""


def _tagged(loader: _TemplateLoader, name: str, node: yaml.Node) -> dict[str, Any]:
    value: Any
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        assert isinstance(node, yaml.MappingNode)
        value = loader.construct_mapping(node, deep=True)
    return {name if name in ("Ref", "Condition") else f"Fn::{name}": value}


_TemplateLoader.add_multi_constructor("!", _tagged)


def parsed(text: str) -> dict[str, Any]:
    template = yaml.load(text, Loader=_TemplateLoader)
    assert isinstance(template, dict)
    return template


def text_of(name: str) -> str:
    return (INFRA / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def bootstrap() -> dict[str, Any]:
    return parsed(text_of("bootstrap.yaml"))


@pytest.fixture(scope="module")
def app() -> dict[str, Any]:
    return parsed(text_of("app.yaml"))


def properties(template: dict[str, Any], resource_type: str) -> dict[str, Any]:
    """The properties of the only resource of that type."""
    (found,) = [
        resource["Properties"]
        for resource in template["Resources"].values()
        if resource["Type"] == resource_type
    ]
    assert isinstance(found, dict)
    return found


def types(template: dict[str, Any]) -> list[str]:
    return sorted(resource["Type"] for resource in template["Resources"].values())


def reference_to(template: dict[str, Any], resource_type: str) -> str:
    """The name that the template gives to the only resource of that type."""
    (name,) = [
        name
        for name, resource in template["Resources"].items()
        if resource["Type"] == resource_type
    ]
    return str(name)


def test_the_loader_reads_the_short_tags() -> None:
    template = parsed("A: !Ref B\nC: !GetAtt D.Arn\nE: !If [F, !Ref G, !Sub '${H}']\n")

    assert template == {
        "A": {"Ref": "B"},
        "C": {"Fn::GetAtt": "D.Arn"},
        "E": {"Fn::If": ["F", {"Ref": "G"}, {"Fn::Sub": "${H}"}]},
    }


# Limited public endpoint


def test_the_only_stage_has_a_rate_and_a_burst_limit(app: dict[str, Any]) -> None:
    """And no `RouteSettings`, which would replace the limits of one route."""
    assert properties(app, "AWS::ApiGatewayV2::Stage") == {
        "ApiId": {"Ref": reference_to(app, "AWS::ApiGatewayV2::Api")},
        "StageName": "$default",
        "AutoDeploy": True,
        "DefaultRouteSettings": {"ThrottlingRateLimit": 2, "ThrottlingBurstLimit": 10},
    }


def test_the_log_group_of_the_function_keeps_fourteen_days(app: dict[str, Any]) -> None:
    assert properties(app, "AWS::Logs::LogGroup") == {
        "LogGroupName": {"Fn::Sub": "/aws/lambda/${FunctionName}"},
        "RetentionInDays": 14,
    }


def test_each_template_creates_these_resources_and_no_other(
    bootstrap: dict[str, Any], app: dict[str, Any]
) -> None:
    """Without storage, a database or a function URL."""
    assert types(bootstrap) == ["AWS::ECR::Repository", "AWS::IAM::OIDCProvider", "AWS::IAM::Role"]
    assert types(app) == [
        "AWS::ApiGatewayV2::Api",
        "AWS::ApiGatewayV2::Integration",
        "AWS::ApiGatewayV2::Route",
        "AWS::ApiGatewayV2::Stage",
        "AWS::IAM::Role",
        "AWS::Lambda::Function",
        "AWS::Lambda::Permission",
        "AWS::Logs::LogGroup",
    ]


_FORBIDDEN = re.compile(
    r"AWS::S3|\bs3:|dynamodb|textract|Lambda::Url|FunctionUrl|api[_-]?key|anthropic|\d{12}",
    re.IGNORECASE,
)


def forbidden(text: str) -> list[str]:
    """Name what no template may have, comments included, because the repository is public."""
    return [found.group() for found in _FORBIDDEN.finditer(text)] + keys_in(text.encode())


@pytest.mark.parametrize(
    "text",
    [
        "Type: AWS::S3::Bucket",
        "Action: s3:PutObject",
        "Type: AWS::DynamoDB::Table",
        "Action: dynamodb:PutItem",
        "Action: textract:AnalyzeDocument",
        "Type: AWS::Lambda::Url",
        "Action: lambda:InvokeFunctionUrl",
        "ANTHROPIC_MODEL: x",
        "API_KEY: !Ref Key",
        "# arn:aws:iam::" + "1" * 12 + ":role/deploy",
        "Key: " + "AKIA" + "A1" * 8,
    ],
)
def test_checker_finds_what_no_template_may_have(text: str) -> None:
    assert len(forbidden(text)) == 1


@pytest.mark.parametrize("name", [*TEMPLATES, "budget.yaml"])
def test_no_template_has_storage_a_credential_or_an_account_number(name: str) -> None:
    text = text_of(name)

    assert "Resources:" in text
    assert forbidden(text) == []


def test_the_function_runs_the_image_with_no_setting(app: dict[str, Any]) -> None:
    """No environment, so no key; no reserved concurrency, which a small quota does not allow."""
    role = reference_to(app, "AWS::IAM::Role")

    assert properties(app, "AWS::Lambda::Function") == {
        "FunctionName": {"Ref": "FunctionName"},
        "PackageType": "Image",
        "Code": {"ImageUri": {"Ref": "ImageUri"}},
        "Architectures": ["x86_64"],
        "Role": {"Fn::GetAtt": f"{role}.Arn"},
        "MemorySize": 512,
        "Timeout": 15,
    }


def test_every_request_goes_through_the_api_to_the_function(app: dict[str, Any]) -> None:
    api = reference_to(app, "AWS::ApiGatewayV2::Api")
    integration = reference_to(app, "AWS::ApiGatewayV2::Integration")
    function = reference_to(app, "AWS::Lambda::Function")

    # Nothing else: with `DisableExecuteApiEndpoint` the public address would not answer.
    assert properties(app, "AWS::ApiGatewayV2::Api") == {
        "Name": {"Ref": "FunctionName"},
        "ProtocolType": "HTTP",
    }
    assert properties(app, "AWS::ApiGatewayV2::Integration") == {
        "ApiId": {"Ref": api},
        "IntegrationType": "AWS_PROXY",
        "IntegrationUri": {"Fn::GetAtt": f"{function}.Arn"},
        "PayloadFormatVersion": "2.0",
    }
    assert properties(app, "AWS::ApiGatewayV2::Route") == {
        "ApiId": {"Ref": api},
        "RouteKey": "$default",
        "Target": {"Fn::Sub": f"integrations/${{{integration}}}"},
    }
    assert app["Outputs"]["ApiUrl"]["Value"] == {"Fn::GetAtt": f"{api}.ApiEndpoint"}


def test_only_that_api_may_call_the_function(app: dict[str, Any]) -> None:
    api = reference_to(app, "AWS::ApiGatewayV2::Api")
    function = reference_to(app, "AWS::Lambda::Function")

    assert properties(app, "AWS::Lambda::Permission") == {
        "Action": "lambda:InvokeFunction",
        "FunctionName": {"Ref": function},
        "Principal": "apigateway.amazonaws.com",
        "SourceArn": {
            "Fn::Sub": "arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:"
            f"${{{api}}}/$default/$default"
        },
    }


@pytest.mark.parametrize(
    ("uri", "accepted"),
    [
        ("0.dkr.ecr.us-east-1.amazonaws.com/nomina-demo@sha256:" + "a" * 64, True),
        ("0.dkr.ecr.us-east-1.amazonaws.com/nomina-demo:latest", False),
        ("0.dkr.ecr.us-east-1.amazonaws.com/nomina-demo@sha256:" + "a" * 63, False),
        ("***.dkr.ecr.us-east-1.amazonaws.com/nomina-demo@sha256:" + "a" * 64, False),
    ],
)
def test_the_image_is_given_by_its_digest(app: dict[str, Any], uri: str, accepted: bool) -> None:
    """A tag can move. The last one is what the summary of the workflow shows."""
    parameter = app["Parameters"]["ImageUri"]

    assert "Default" not in parameter
    assert (re.search(parameter["AllowedPattern"], uri) is not None) is accepted


# Least-privilege roles


def statements(role: dict[str, Any]) -> list[dict[str, Any]]:
    """Everything that a role allows. It may have one policy of its own, and nothing else."""
    assert role.keys() == {"AssumeRolePolicyDocument", "Policies"}
    (policy,) = role["Policies"]
    found = policy["PolicyDocument"]["Statement"]
    assert isinstance(found, list)
    return found


def test_only_one_subject_of_github_may_assume_the_deploy_role(bootstrap: dict[str, Any]) -> None:
    provider = reference_to(bootstrap, "AWS::IAM::OIDCProvider")
    host = "token.actions.githubusercontent.com"
    existing = {"Fn::Sub": f"arn:${{AWS::Partition}}:iam::${{AWS::AccountId}}:oidc-provider/{host}"}

    trust = properties(bootstrap, "AWS::IAM::Role")["AssumeRolePolicyDocument"]
    assert trust["Statement"] == [
        {
            "Effect": "Allow",
            "Principal": {"Federated": {"Fn::If": ["CreateProvider", {"Ref": provider}, existing]}},
            "Action": "sts:AssumeRoleWithWebIdentity",
            "Condition": {
                "StringEquals": {
                    f"{host}:aud": "sts.amazonaws.com",
                    f"{host}:sub": {"Ref": "GitHubSubject"},
                }
            },
        }
    ]


def test_the_provider_of_github_is_created_unless_the_account_has_it(
    bootstrap: dict[str, Any],
) -> None:
    provider = bootstrap["Resources"][reference_to(bootstrap, "AWS::IAM::OIDCProvider")]

    assert provider["Condition"] == "CreateProvider"
    assert provider["Properties"] == {
        "Url": "https://token.actions.githubusercontent.com",
        "ClientIdList": ["sts.amazonaws.com"],
    }
    assert bootstrap["Conditions"] == {
        "CreateProvider": {"Fn::Equals": [{"Ref": "CreateOidcProvider"}, "true"]}
    }
    assert bootstrap["Parameters"]["CreateOidcProvider"]["AllowedValues"] == ["true", "false"]


@pytest.mark.parametrize(
    ("subject", "accepted"),
    [
        ("repo:owner/repo:environment:demo", True),
        ("repo:owner@12/repo@34:environment:demo", True),
        ("repo:owner/*:environment:demo", False),
        ("repo:owner/repo:environment:demo2", False),
        ("repo:owner/repo:environment:other", False),
        ("repo:owner/repo:ref:refs/heads/main", False),
        ("x-repo:owner/repo:environment:demo", False),
    ],
)
def test_the_subject_is_one_repository_in_the_environment_demo(
    bootstrap: dict[str, Any], subject: str, accepted: bool
) -> None:
    parameter = bootstrap["Parameters"]["GitHubSubject"]

    assert "Default" not in parameter
    assert (re.search(parameter["AllowedPattern"], subject) is not None) is accepted


def test_the_deploy_role_publishes_the_image_and_updates_the_function(
    bootstrap: dict[str, Any],
) -> None:
    repository = reference_to(bootstrap, "AWS::ECR::Repository")

    assert statements(properties(bootstrap, "AWS::IAM::Role")) == [
        {"Effect": "Allow", "Action": "ecr:GetAuthorizationToken", "Resource": "*"},
        {
            "Effect": "Allow",
            "Action": [
                "ecr:BatchCheckLayerAvailability",
                "ecr:InitiateLayerUpload",
                "ecr:UploadLayerPart",
                "ecr:CompleteLayerUpload",
                "ecr:PutImage",
                "ecr:BatchGetImage",
                "ecr:GetDownloadUrlForLayer",
                "ecr:DescribeImages",
            ],
            "Resource": {"Fn::GetAtt": f"{repository}.Arn"},
        },
        {
            "Effect": "Allow",
            "Action": [
                "lambda:UpdateFunctionCode",
                "lambda:GetFunction",
                "lambda:GetFunctionConfiguration",
            ],
            "Resource": FUNCTION_ARN,
        },
    ]


def test_the_function_only_writes_its_own_log(app: dict[str, Any]) -> None:
    role = properties(app, "AWS::IAM::Role")
    log_group = reference_to(app, "AWS::Logs::LogGroup")

    assert role["AssumeRolePolicyDocument"]["Statement"] == [
        {
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }
    ]
    assert statements(role) == [
        {
            "Effect": "Allow",
            "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
            "Resource": {"Fn::GetAtt": f"{log_group}.Arn"},
        }
    ]


def test_lambda_pulls_the_image_for_the_one_function(bootstrap: dict[str, Any]) -> None:
    policy = properties(bootstrap, "AWS::ECR::Repository")["RepositoryPolicyText"]

    assert policy["Statement"] == [
        {
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"],
            "Condition": {"ArnEquals": {"aws:SourceArn": FUNCTION_ARN}},
        }
    ]


def test_the_repository_has_a_name_two_policies_and_no_other_setting(
    bootstrap: dict[str, Any],
) -> None:
    """A tag can be written again, because a run is repeated for the same commit."""
    repository = properties(bootstrap, "AWS::ECR::Repository")

    assert repository.keys() == {"RepositoryName", "LifecyclePolicy", "RepositoryPolicyText"}
    assert repository["RepositoryName"] == {"Ref": "FunctionName"}
    assert repository["LifecyclePolicy"].keys() == {"LifecyclePolicyText"}
    assert repository["RepositoryPolicyText"].keys() == {"Version", "Statement"}


def test_the_repository_keeps_the_last_three_images(bootstrap: dict[str, Any]) -> None:
    lifecycle = properties(bootstrap, "AWS::ECR::Repository")["LifecyclePolicy"]

    (rule,) = yaml.safe_load(lifecycle["LifecyclePolicyText"])["rules"]
    assert rule["selection"] == {
        "tagStatus": "any",
        "countType": "imageCountMoreThan",
        "countNumber": 3,
    }
    assert rule["action"] == {"type": "expire"}


def every_statement(value: Any) -> Iterator[dict[str, Any]]:
    """Find each statement of a policy, wherever the template has it."""
    if isinstance(value, dict):
        if "Effect" in value:
            yield value
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from every_statement(item)


def too_wide(statement: dict[str, Any]) -> list[str]:
    """List the actions of a statement that no role may have. To create a log stream is the one
    exception, and `test_the_function_only_writes_its_own_log` limits it to that log."""
    actions = statement["Action"]
    listed = [actions] if isinstance(actions, str) else actions
    return [
        action
        for action in listed
        if action != "logs:CreateLogStream"
        and re.search(r"\*|^iam:|:(Create|Delete|Put(?!Image$|LogEvents$))", action)
    ]


@pytest.mark.parametrize(
    "action",
    ["*", "ecr:*", "lambda:Get*", "iam:PassRole", "lambda:CreateFunction", "ecr:DeleteRepository"],
)
def test_checker_finds_an_action_that_no_role_may_have(action: str) -> None:
    allowed = "ecr:PutImage"
    template = {"Role": {"Policies": [{"Effect": "Allow", "Action": [allowed, action]}]}}

    (statement,) = every_statement(template)
    assert too_wide(statement) == [action]
    assert too_wide({"Action": action}) == [action]


@pytest.mark.parametrize(("name", "expected"), [("bootstrap.yaml", 5), ("app.yaml", 2)])
def test_no_role_changes_iam_or_creates_or_deletes(name: str, expected: int) -> None:
    found = list(every_statement(parsed(text_of(name))))

    assert len(found) == expected
    assert [action for statement in found for action in too_wide(statement)] == []


def test_the_only_wildcard_has_a_comment_with_its_reason() -> None:
    lines = "\n".join(text_of(name) for name in TEMPLATES).splitlines()
    code = [re.sub(r"(^|\s)#.*$", "", line) for line in lines]

    (at,) = [number for number, line in enumerate(code) if "*" in line.replace("[^*]", "")]
    assert code[at].strip() == 'Resource: "*"'
    before = "\n".join(lines[at - 4 : at])
    assert re.search(r"# .*ecr:GetAuthorizationToken .*cannot", before)


def test_both_templates_name_the_same_function(
    bootstrap: dict[str, Any], app: dict[str, Any]
) -> None:
    """The role, the repository and the function are tied by this name only."""
    names = [template["Parameters"]["FunctionName"] for template in (bootstrap, app)]

    assert [name["Default"] for name in names] == ["nomina-demo"] * 2


def test_the_bootstrap_gives_the_role_to_configure_in_github(bootstrap: dict[str, Any]) -> None:
    role = reference_to(bootstrap, "AWS::IAM::Role")

    assert bootstrap["Outputs"]["DeployRoleArn"]["Value"] == {"Fn::GetAtt": f"{role}.Arn"}
