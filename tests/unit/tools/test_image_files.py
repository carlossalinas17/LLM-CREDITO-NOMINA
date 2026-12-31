"""How the image is built, and how CI runs it. That it works is proven by the job itself."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]


def text_of(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_every_image_that_the_build_starts_from_is_pinned_by_its_digest() -> None:
    dockerfile = text_of("Dockerfile")
    stages = set(re.findall(r"^FROM .* AS (\w+)$", dockerfile, re.MULTILINE))
    used = re.findall(r"^FROM (\S+)|--from=(\S+)", dockerfile, re.MULTILINE)
    outside = {first or second for first, second in used} - stages

    assert len(outside) == 3  # Python, uv and the adapter
    for image in outside:
        assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", image)


def last_stage() -> str:
    """What builds the image itself. The stages before it leave only what this one copies."""
    return text_of("Dockerfile").split("\nFROM ")[-1]


def test_the_server_does_not_run_as_root() -> None:
    before, _ = last_stage().split("\nCMD ")

    assert re.findall(r"^USER (.+)$", before, re.MULTILINE) == ["nobody"]


def test_the_adapter_is_where_lambda_looks_for_extensions() -> None:
    copied = r"^COPY --from=public\.ecr\.aws/awsguru/aws-lambda-adapter\S+ (.+)$"

    assert re.findall(copied, last_stage(), re.MULTILINE) == [
        "/lambda-adapter /opt/extensions/lambda-adapter"
    ]


def test_the_environment_of_the_image_has_no_group() -> None:
    """The groups have the tests, the corpus, the providers and the embedding model."""
    dockerfile = text_of("Dockerfile")

    (sync,) = re.findall(r"^RUN .*uv sync (.+)$", dockerfile, re.MULTILINE)
    assert sync.split() == ["--locked", "--no-default-groups"]
    assert "UV_PROJECT_ENVIRONMENT=/opt/venv uv sync" in dockerfile
    assert "COPY --from=build /opt/venv /opt/venv\n" in last_stage()


def test_the_image_says_the_commit_it_was_built_from() -> None:
    _, after = last_stage().split("\nARG COMMIT\n")

    assert re.search(r'^RUN .*echo "\$COMMIT" > COMMIT$', after, re.MULTILINE)
    build, run, check = re.findall(
        r"docker (?:build|run|exec) .+?(?=\n +- name|\n +# )",
        text_of(".github/workflows/ci.yml"),
        re.DOTALL,
    )
    assert '--build-arg COMMIT="$GITHUB_SHA"' in build
    assert "COMMIT" not in run
    assert '--commit "$GITHUB_SHA"' in check


def test_the_server_listens_where_the_adapter_and_the_workflow_ask() -> None:
    """The adapter asks on port 8080 unless a variable changes it."""
    dockerfile = text_of("Dockerfile")

    assert '"--host", "0.0.0.0", "--port", "8080"' in dockerfile
    assert re.findall(r"^EXPOSE (.+)$", dockerfile, re.MULTILINE) == ["8080"]
    assert "_PORT" not in dockerfile
    assert "--url http://127.0.0.1:8080 " in text_of(".github/workflows/ci.yml")


def test_the_build_uses_the_version_of_uv_of_the_workflow() -> None:
    (version,) = re.findall(r'version: "([\d.]+)"', text_of(".github/workflows/ci.yml"))

    assert f"astral-sh/uv:{version}@sha256:" in text_of("Dockerfile")


def test_nothing_enters_the_build_unless_it_is_named() -> None:
    lines = [line for line in text_of(".dockerignore").splitlines() if not line.startswith("#")]

    assert lines[0] == "*"
    assert len(lines) > 1
    assert all(line.startswith("!") for line in lines[1:])
    named = " ".join(lines[1:])
    for excluded in ("tests", "tools", "openspec", "ledger", "trial", "recordings/*", ".env"):
        assert excluded not in named


def test_the_image_starts_the_public_demo_without_the_log_of_urls() -> None:
    (command,) = re.findall(r"^CMD (.+)$", text_of("Dockerfile"), re.MULTILINE)

    assert command.startswith('["uvicorn", "app.api.public:app", ')
    assert '"--no-access-log"' in command


def test_the_workflow_runs_the_image_without_a_network_and_with_a_key() -> None:
    workflow = text_of(".github/workflows/ci.yml")
    (run,) = re.findall(r"docker run (.+?) nomina-demo\n", workflow, re.DOTALL)

    for option in ("--network none", "--read-only", "--tmpfs /tmp", "--env ANTHROPIC_API_KEY="):
        assert option in run
    assert "--publish" not in run
    assert "--root / " in workflow
    assert "< tools/container_smoke.py" in workflow
    assert "git ls-files -z | python3 tools/secret_scan.py" in workflow


_IGNORED = re.compile(r"""\|\|\s*(true|:)["']?\s*$|\bcontinue-on-error\b""", re.MULTILINE)
_PIPE = re.compile(r"(?<!\|)(?<!: )\|(?!\|)")  # neither `||` nor the mark of a block of YAML


def muted_steps(job: str) -> list[str]:
    """List the steps that pass when their command fails. A pipe has the exit code of its last
    command, unless `pipefail` is set: the default shell of a step does not set it."""
    steps = re.split(r"^ {6}- ", re.sub(r"(^|\s)#.*$", "", job, flags=re.MULTILINE), flags=re.M)[1:]
    return [
        step
        for step in steps
        if _IGNORED.search(step) or (_PIPE.search(step) and "set -o pipefail" not in step)
    ]


@pytest.mark.parametrize(
    "run",
    [
        "run: docker exec demo python - || true",
        "run: docker exec demo python - || :",
        'run: "docker exec demo python - || true"',
        "run: >\n          docker exec demo\n          python - || true",
        "run: >\n          docker exec demo ||\n          true",
        "run: |\n          docker exec demo python - || true\n          docker logs demo",
        "run: docker exec demo python - | tee log",
        "run: >\n          docker exec demo python -\n          | tee log",
        "run: |\n          docker exec demo python - |\n          tee log",
        "run: docker exec demo python -\n        continue-on-error: true",
    ],
)
def test_checker_finds_a_step_that_cannot_fail(run: str) -> None:
    job = (
        f"    steps:\n      - name: One\n        run: docker ps\n      - name: Two\n        {run}\n"
    )

    (found,) = muted_steps(job)

    assert found.startswith("name: Two\n")


def test_checker_accepts_a_step_that_can_fail() -> None:
    job = """\
    steps:
      - name: Build # never || true
        run: test -f Dockerfile || exit 1
      - name: Report
        run: |
          set -o pipefail
          docker images | tee log
"""

    assert muted_steps(job) == []


def test_every_step_of_the_image_can_fail() -> None:
    job = text_of(".github/workflows/ci.yml").split("\n  image:\n")[1]

    assert len(re.findall(r"^ {8}run: ", job, re.MULTILINE)) == 5
    assert "docker image inspect" in job
    assert muted_steps(job) == []
