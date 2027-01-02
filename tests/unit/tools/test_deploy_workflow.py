"""The deploy workflow: what starts it, what it may do, and what its commands do in order.

Its commands run here in a real shell, against programs that only write down how they were called.
Nothing asks AWS, GitHub or a registry. That the real ones accept them is proven by the first run.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml

from tools import container_smoke

ROOT = Path(__file__).parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yml"

COMMIT = "c" * 40
DIGEST = "sha256:" + "d" * 64
REGISTRY = "ACCOUNT.dkr.ecr.us-east-1.amazonaws.com"
IMAGE = f"{REGISTRY}/nomina-demo@{DIGEST}"
URL = "https://demo.example"
SUBJECT = "repo:owner@1/repo@2:environment:demo"


@pytest.fixture(scope="module")
def workflow() -> dict[Any, Any]:
    parsed = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)
    return parsed


@pytest.fixture(scope="module")
def job(workflow: dict[Any, Any]) -> dict[str, Any]:
    """Its only job."""
    (found,) = workflow["jobs"].values()
    assert isinstance(found, dict)
    return found


# What starts it and what it may do


def test_it_starts_by_hand_or_on_a_push_to_a_release_branch(workflow: dict[Any, Any]) -> None:
    triggers = workflow[True]  # YAML 1.1 reads the key `on` as true

    assert triggers == {"workflow_dispatch": None, "push": {"branches": ["release/**"]}}


def test_it_runs_one_at_a_time_and_has_no_other_setting(workflow: dict[Any, Any]) -> None:
    """It may only read the code and ask for its token. With `shell: bash`, a pipe fails when any of
    its commands fails."""
    settings = {name: value for name, value in workflow.items() if name not in (True, "jobs")}

    assert settings == {
        "name": "Deploy",
        "permissions": {"contents": "read", "id-token": "write"},
        "concurrency": "demo",
        "defaults": {"run": {"shell": "bash"}},
    }


def test_its_job_runs_in_the_protected_environment_and_has_no_other_setting(
    job: dict[str, Any],
) -> None:
    """Another one could skip the job, hide its failure, or change its runner or its shell."""
    settings = {name: value for name, value in job.items() if name != "steps"}

    assert settings == {
        "runs-on": "ubuntu-24.04",
        "environment": "demo",
        "env": {"NAME": "nomina-demo"},
    }


def test_its_actions_are_pinned_by_commit(job: dict[str, Any]) -> None:
    used = [step["uses"] for step in job["steps"] if "uses" in step]

    assert [action.split("@")[0] for action in used] == [
        "actions/checkout",
        "aws-actions/configure-aws-credentials",
    ]
    for action in used:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action)
    assert used[0] in (WORKFLOW.parent / "ci.yml").read_text(encoding="utf-8")
    assert job["steps"][0]["with"] == {"persist-credentials": False}


def test_it_takes_the_role_from_the_environment_and_hides_the_account(job: dict[str, Any]) -> None:
    (role,) = [step for step in job["steps"] if "aws-actions/" in step.get("uses", "")]

    assert role["with"] == {
        "role-to-assume": "${{ secrets.AWS_DEPLOY_ROLE_ARN }}",
        "aws-region": "${{ vars.AWS_REGION }}",
        "mask-aws-account-id": True,
    }


def test_the_role_is_its_only_secret() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")

    assert re.findall(r"\bsecrets\b.*", text) == ["secrets.AWS_DEPLOY_ROLE_ARN }}"]
    assert re.search(r"\d{12}", re.sub(r"@[0-9a-f]{40}", "", text)) is None


def test_no_value_from_outside_is_part_of_a_command(job: dict[str, Any]) -> None:
    scripts = [step["run"] for step in job["steps"] if "run" in step]

    assert len(scripts) == 4
    assert [script for script in scripts if "${{" in script] == []


def test_no_step_hides_a_failure(job: dict[str, Any]) -> None:
    assert len(job["steps"]) == 6
    for step in job["steps"]:
        assert step.keys() <= {"name", "id", "uses", "with", "env", "run"}
        assert "||" not in step.get("run", "")


def test_it_updates_the_function_that_the_templates_create(job: dict[str, Any]) -> None:
    template = (ROOT / "infra" / "app.yaml").read_text(encoding="utf-8")
    (name,) = re.findall(r"^    Default: (.+)$", template, re.MULTILINE)

    assert job["env"] == {"NAME": name}


# What its commands do


def _shell() -> str | None:
    """Find Bash. On Windows, the one of Git: the one in the path may be another system."""
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")
    if git is None:
        return None
    where = subprocess.run([git, "--exec-path"], capture_output=True, text=True, check=True)
    bash = Path(where.stdout.strip()).parents[2] / "usr" / "bin" / "bash.exe"
    return str(bash) if bash.is_file() else None


BASH = _shell()
needs_bash = pytest.mark.skipif(
    BASH is None and "CI" not in os.environ, reason="Bash is not installed"
)

# Each program adds its arguments to `calls`, one call for each line, and fails if its turn is named
# in the variable FAILS.
_FAKES = {
    "aws": r"""
        case "$1 $2" in
          "ecr get-login-password") echo a-password ;;
          "ecr describe-images") printf '%s\t%s\n' "$FAKE_DIGEST" 56000000 ;;
        esac
    """,
    "docker": '[ "$1" != login ] || cat > "$FAKES/password"',
    "curl": r"""
        case "$*" in
          *audience*) printf '{"value": "%s"}' "$FAKE_TOKEN" ;;
          *)
            for argument; do
              [ "$previous" != --write-out ] || format=$argument
              previous=$argument
            done
            format=${format//'%{http_code}'/$FAKE_STATUS}
            printf -- "${format//'%{time_total}'/3.25}"
            if [[ "$*" == *--fail* ]] && [ "$FAKE_STATUS" -ge 400 ]; then exit 22; fi
            ;;
        esac
    """,
    "python3": '[ "$1" != -c ] || "$REAL_PYTHON" "$@"',
}
_FAKE = """#!/bin/bash
echo "{name} $*" >> "$FAKES/calls"
if [ -n "$FAILS" ] && [[ "{name} $*" == *"$FAILS"* ]]; then
  echo "refused" >&2
  exit 254
fi
{answer}
"""


@dataclass
class Run:
    """A run of the workflow: whether it ended well, and what it left."""

    passed: bool = True
    output: str = ""
    summary: str = ""
    calls: list[str] = field(default_factory=list)

    def called(self, text: str) -> list[str]:
        return [call for call in self.calls if text in call]


def a_token() -> str:
    """A token like the ones of GitHub. The `?` gives a character that only its alphabet has."""
    claims = json.dumps({"sub": SUBJECT, "aud": "sts.amazonaws.com", "x": "??>>"}).encode()
    return f"header.{base64.urlsafe_b64encode(claims).decode().rstrip('=')}.signature"


def run_it(job: dict[str, Any], folder: Path, fails: str = "", status: int = 200) -> Run:
    """Run the commands of each step as the runner does, and stop at the first one that fails. The
    public address answers with that status."""
    assert BASH is not None, "Bash is needed in CI"
    for name, answer in _FAKES.items():
        program = folder / name
        program.write_text(_FAKE.format(name=name, answer=answer), encoding="utf-8", newline="\n")
        program.chmod(0o755)
    for name in ("calls", "env", "summary"):
        (folder / name).touch()
    expressions = {
        "steps.role.outputs.aws-account-id": "ACCOUNT",
        "vars.AWS_REGION": "us-east-1",
        "vars.DEMO_URL": URL,
    }
    environment = {
        **os.environ,
        **job["env"],
        "PATH": os.pathsep.join([str(folder), str(Path(BASH).parent)]),
        "FAKES": folder.as_posix(),
        "FAKE_DIGEST": DIGEST,
        "FAKE_STATUS": str(status),
        "FAKE_TOKEN": a_token(),
        "FAILS": fails,
        "REAL_PYTHON": Path(sys.executable).as_posix(),
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "request-token",
        "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.example/?a=1",
        "GITHUB_ENV": (folder / "env").as_posix(),
        "GITHUB_SHA": COMMIT,
        "GITHUB_STEP_SUMMARY": (folder / "summary").as_posix(),
    }
    run = Run()
    for step in job["steps"]:
        if "run" not in step:
            continue
        own = {
            name: re.sub(r"\$\{\{ (\S+) \}\}", lambda found: expressions[found[1]], value)
            for name, value in step.get("env", {}).items()
        }
        for line in (folder / "env").read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            own[name] = value
        script = folder / "step.sh"
        script.write_text(step["run"], encoding="utf-8", newline="\n")
        done = subprocess.run(
            [BASH, "--noprofile", "--norc", "-eo", "pipefail", script.as_posix()],
            env={**environment, **own},
            capture_output=True,
            text=True,
            timeout=60,
        )
        run.output += done.stdout + done.stderr
        if done.returncode != 0:
            run.passed = False
            break
    run.summary = (folder / "summary").read_text(encoding="utf-8")
    run.calls = (folder / "calls").read_text(encoding="utf-8").splitlines()
    return run


@needs_bash
def test_it_deploys_the_image_by_its_digest(job: dict[str, Any], tmp_path: Path) -> None:
    run = run_it(job, tmp_path)

    assert run.passed, run.output
    (update,) = run.called("update-function-code")
    assert f"--function-name nomina-demo --image-uri {IMAGE}" in update
    order = ("docker login", "--push", "describe-images", "update-function-code", "lambda wait")
    found = [[part in call for call in run.calls].index(True) for part in order]
    assert found == sorted(found)
    assert f"--image-ids imageTag={COMMIT}" in run.called("describe-images")[0]


@needs_bash
def test_it_publishes_one_architecture_without_attestations(
    job: dict[str, Any], tmp_path: Path
) -> None:
    """Lambda refuses an image with several. The commit is the tag, and what the image says."""
    run = run_it(job, tmp_path)

    (build,) = run.called("docker buildx build ")
    assert set(build.split()[3:]) == {
        "--platform",
        "linux/amd64",
        "--provenance=false",
        "--sbom=false",
        "--build-arg",
        f"COMMIT={COMMIT}",
        "--tag",
        f"{REGISTRY}/nomina-demo:{COMMIT}",
        "--push",
        ".",
    }


@needs_bash
def test_the_password_of_the_registry_is_not_in_a_command(
    job: dict[str, Any], tmp_path: Path
) -> None:
    run = run_it(job, tmp_path)

    (login,) = run.called("docker login")
    assert login == f"docker login --username AWS --password-stdin {REGISTRY}"
    assert (tmp_path / "password").read_text(encoding="utf-8").strip() == "a-password"
    assert "a-password" not in run.output


@needs_bash
def test_the_public_address_is_checked_with_the_commit_one_sample_and_one_question(
    job: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str, bool]] = []

    def answers(url: str, commit: str, first_only: bool) -> list[str]:
        asked.append((url, commit, first_only))
        return []

    run = run_it(job, tmp_path)

    command, script, *arguments = run.calls[-1].split()
    assert (command, script) == ("python3", "tools/container_smoke.py")
    assert (ROOT / script).is_file()
    monkeypatch.setattr(container_smoke, "wrong_answers", answers)
    assert container_smoke.main(arguments) == 0
    assert asked == [(URL, COMMIT, True)]


def first_request(run: Run) -> str:
    """What the summary says of it."""
    (line,) = [line for line in run.summary.splitlines() if "First request" in line]
    return line.partition(": ")[2]


@needs_bash
def test_the_summary_has_the_image_its_size_and_the_time_of_the_first_request(
    job: dict[str, Any], tmp_path: Path
) -> None:
    run = run_it(job, tmp_path)

    assert IMAGE in run.summary
    assert "56000000" in run.summary
    assert first_request(run) == "HTTP 200, 3.25 s"
    requests = run.called(f"{URL}/api/health")
    assert len(requests) == 1
    assert run.calls.index(requests[0]) > run.calls.index(run.called("lambda wait")[0])


@needs_bash
@pytest.mark.parametrize("status", [429, 503])
def test_the_time_of_an_error_is_not_shown_as_the_one_of_an_answer(
    job: dict[str, Any], tmp_path: Path, status: int
) -> None:
    run = run_it(job, tmp_path, status=status)

    assert first_request(run) == f"HTTP {status}, 3.25 s"
    assert not run.passed
    assert run.called("container_smoke") == []


@needs_bash
def test_without_a_function_it_writes_the_image_and_fails(
    job: dict[str, Any], tmp_path: Path
) -> None:
    """The first run of a deployment: the function is created from the image that it published."""
    run = run_it(job, tmp_path, fails="update-function-code")

    assert not run.passed
    assert IMAGE in run.summary
    assert run.called("lambda wait") == []
    assert run.called("container_smoke") == []


@needs_bash
@pytest.mark.parametrize(
    "fails", ["get-login-password", "docker login", "--push", "describe-images"]
)
def test_an_image_that_was_not_published_is_not_deployed(
    job: dict[str, Any], tmp_path: Path, fails: str
) -> None:
    run = run_it(job, tmp_path, fails=fails)

    assert not run.passed
    assert run.called(fails) != []
    assert run.called("update-function-code") == []
    assert run.summary == ""


@needs_bash
@pytest.mark.parametrize("fails", ["lambda wait", "/api/health", "container_smoke"])
def test_it_fails_when_the_new_version_does_not_answer(
    job: dict[str, Any], tmp_path: Path, fails: str
) -> None:
    run = run_it(job, tmp_path, fails=fails)

    assert not run.passed
    assert fails in run.calls[-1]


@needs_bash
def test_it_shows_the_subject_of_its_token_and_not_the_token(
    job: dict[str, Any], tmp_path: Path
) -> None:
    """A trust condition that does not match is the first thing to fail in a new account."""
    run = run_it(job, tmp_path)

    assert run.output.splitlines()[0] == SUBJECT
    assert a_token().split(".")[1] not in run.output
    assert "audience=sts.amazonaws.com" in run.calls[0]
    assert "request-token" not in run.output
