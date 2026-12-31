"""The script that proves an image. It has to fail for each thing that would make it wrong."""

import inspect
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.public import public_app
from tests.corpus import copy_of_data
from tests.web import served
from tools import secret_scan
from tools.container_smoke import (
    KEY_FORMATS,
    PACKAGES,
    keys_in,
    main,
    wrong_answers,
    wrong_files,
)

ROOT = Path(__file__).parents[3]
SCRIPT = ROOT / "tools" / "container_smoke.py"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
UPLOAD = "/api/receipts/analysis"
QUESTION = "/api/questions/answer"
FIRST_SAMPLE = "/api/samples/nomina-004/analysis"
FIRST_QUESTION = "/api/questions/Q01/answer"
POLICY = {"Content-Security-Policy": "default-src 'self'"}


@pytest.fixture(scope="module")
def public(tmp_path_factory: pytest.TempPathFactory) -> ASGIApp:
    directory = tmp_path_factory.mktemp("package")
    (directory / "COMMIT").write_text(COMMIT, encoding="ascii")
    return public_app(copy_of_data(directory / "data"), directory / "COMMIT")


@pytest.fixture(scope="module")
def url(public: ASGIApp) -> Iterator[str]:
    with served(public, access_log=False) as address:
        yield address


class Altered:
    """The public demo, with another answer in one address."""

    def __init__(self, app: ASGIApp, path: str, answer: Response) -> None:
        self._app, self._path, self._answer = app, path, answer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        altered = scope["type"] == "http" and scope["path"] == self._path
        await (self._answer if altered else self._app)(scope, receive, send)


def problems_with(app: ASGIApp, path: str, answer: Response) -> list[str]:
    with served(Altered(app, path, answer), access_log=False) as address:
        return list(wrong_answers(address, COMMIT))


# What the package answers.


def test_the_public_demo_has_nothing_wrong(url: str) -> None:
    assert list(wrong_answers(url, COMMIT)) == []


def test_every_listed_item_is_asked_for(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    ask = sys.modules["tools.container_smoke"].ask

    def note(url: str, path: str, *rest: Any) -> Any:
        asked.append(path)
        return ask(url, path, *rest)

    monkeypatch.setattr("tools.container_smoke.ask", note)

    assert list(wrong_answers(url, COMMIT)) == []
    everything = [path for path in asked if path.endswith(("/analysis", "/answer"))]
    asked.clear()
    assert list(wrong_answers(url, COMMIT, first_only=True)) == []
    first = [path for path in asked if path.endswith(("/analysis", "/answer"))]

    assert len(everything) == len(set(everything)) == 6 + 20 + 2
    assert first == [FIRST_SAMPLE, FIRST_QUESTION, UPLOAD, QUESTION]


def test_an_answer_that_was_lost_is_asked_for_again(
    url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server refuses an input before it has read it all, so the connection can be cut."""
    lost: list[str] = []
    ask = sys.modules["tools.container_smoke"].ask

    def lose_the_first(url: str, path: str, *rest: Any) -> Any:
        if path in (UPLOAD, QUESTION) and path not in lost:
            lost.append(path)
            return None
        return ask(url, path, *rest)

    monkeypatch.setattr("tools.container_smoke.ask", lose_the_first)

    assert list(wrong_answers(url, COMMIT)) == []
    assert lost == [UPLOAD, QUESTION]


def test_another_commit_fails(url: str) -> None:
    (problem,) = wrong_answers(url, "f" * 40)

    assert problem.startswith("health: ")
    assert COMMIT in problem


def test_an_image_without_its_samples_fails(tmp_path: Path) -> None:
    with served(public_app(tmp_path, tmp_path / "COMMIT"), access_log=False) as address:
        (problem,) = wrong_answers(address, COMMIT)

    assert "503" in problem
    assert "not_ready" in problem


@pytest.mark.parametrize(
    "health",
    [
        JSONResponse({"status": "ok", "mode": "local_live", "commit": COMMIT}),
        JSONResponse({"status": "ok", "mode": "public", "commit": COMMIT, "region": "x"}),
        JSONResponse({"status": "ok", "mode": "public", "commit": COMMIT}, 500),
        Response("<html>", media_type="text/html"),
    ],
    ids=["another mode", "more than it should", "an error", "not JSON"],
)
def test_another_health_fails(health: Response, public: ASGIApp) -> None:
    (problem,) = problems_with(public, "/api/health", health)

    assert problem.startswith("health: ")


def test_a_redirect_is_not_an_answer(public: ASGIApp, url: str) -> None:
    """Even when what it points to is right."""
    health = httpx.get(f"{url}/api/health").json()
    catalog = httpx.get(f"{url}/api/catalog").json()
    moved = RedirectResponse("/moved", headers=POLICY)

    (problem,) = problems_with(
        Altered(public, "/moved", JSONResponse(health, headers=POLICY)), "/api/health", moved
    )
    assert problem.startswith("health: 307 ")

    problems = problems_with(
        Altered(public, "/moved", JSONResponse(catalog, headers=POLICY)), "/api/catalog", moved
    )
    assert "catalog: 307 [None, None, None]" in problems


@pytest.mark.parametrize(("status", "mode"), [(500, "public"), (200, "local_replay"), (200, None)])
def test_another_catalog_fails(status: int, mode: str | None, public: ASGIApp, url: str) -> None:
    catalog = httpx.get(f"{url}/api/catalog").json() | {"mode": mode}

    problems = problems_with(public, "/api/catalog", JSONResponse(catalog, status, POLICY))

    assert problems == [f"catalog: {status} {[mode, False, False]}"]


@pytest.mark.parametrize(("name", "expected"), [("samples", 6), ("questions", 20)])
@pytest.mark.parametrize("difference", [-1, 1])
def test_a_list_of_another_length_fails(
    difference: int, name: str, expected: int, public: ASGIApp, url: str
) -> None:
    catalog = httpx.get(f"{url}/api/catalog").json()
    listed = catalog[name]
    catalog[name] = listed[:-1] if difference < 0 else [*listed, listed[0]]

    problems = problems_with(public, "/api/catalog", JSONResponse(catalog, headers=POLICY))

    assert problems == [f"catalog: {expected + difference} {name}, not {expected}"]


@pytest.mark.parametrize("name", ["samples", "questions"])
def test_an_empty_list_fails(name: str, public: ASGIApp, url: str) -> None:
    catalog = httpx.get(f"{url}/api/catalog").json() | {name: []}

    (problem,) = problems_with(public, "/api/catalog", JSONResponse(catalog, headers=POLICY))

    assert problem.startswith(f"catalog: 0 {name}, ")


@pytest.mark.parametrize("name", ["upload", "free_text"])
def test_a_catalog_that_offers_an_input_fails(name: str, public: ASGIApp, url: str) -> None:
    catalog = httpx.get(f"{url}/api/catalog").json() | {name: True}

    (problem,) = problems_with(public, "/api/catalog", JSONResponse(catalog, headers=POLICY))

    assert problem.startswith("catalog: 200 ['public', ")


@pytest.mark.parametrize(
    "path", ["/api/samples/nomina-030/analysis", "/api/questions/Q20/answer"], ids=["last", "last"]
)
@pytest.mark.parametrize(
    "answer",
    [
        JSONResponse({"origin": {"code": "live"}}),
        JSONResponse({"origin": {"code": "recorded"}}, 500),
        JSONResponse({}),
        JSONResponse({"origin": None}),
    ],
    ids=["live", "an error", "no origin", "null origin"],
)
def test_a_result_that_is_not_recorded_fails(answer: Response, path: str, public: ASGIApp) -> None:
    problems = problems_with(public, path, answer)

    assert f"{path}: not a recorded result" in problems


@pytest.mark.parametrize(
    ("path", "missing"), [(FIRST_SAMPLE, "capacity"), (FIRST_QUESTION, "citations")]
)
def test_a_result_without_its_fields_or_with_an_error_fails(
    path: str, missing: str, public: ASGIApp, url: str
) -> None:
    result = httpx.post(url + path).json()
    assert problems_with(public, path, JSONResponse(result, headers=POLICY)) == []

    incomplete = {name: value for name, value in result.items() if name != missing}
    for wrong in (incomplete, result | {"code": "not_ready"}):
        problems = problems_with(public, path, JSONResponse(wrong, headers=POLICY))
        assert problems == [f"{path}: not a recorded result"]


@pytest.mark.parametrize("path", [UPLOAD, QUESTION])
@pytest.mark.parametrize(
    "answer",
    [JSONResponse({"origin": {"code": "recorded"}}), JSONResponse({"code": "no_recording"}, 409)],
    ids=["answered", "refused for another reason"],
)
def test_an_accepted_input_fails(answer: Response, path: str, public: ASGIApp) -> None:
    assert f"{path}: not refused as the public demo does" in problems_with(public, path, answer)


@pytest.mark.parametrize("path", ["/", "/static/app.js", "/static/app.css"])
def test_a_page_that_does_not_load_fails(path: str, public: ASGIApp) -> None:
    missing = problems_with(public, path, Response("", 404))
    wrong_type = problems_with(public, path, Response("", media_type="text/plain"))

    assert f"{path}: it does not load" in missing
    assert f"{path}: it does not load" in wrong_type


def test_a_page_without_the_element_of_its_script_fails(public: ASGIApp) -> None:
    page = HTMLResponse("<!doctype html><title>Demo</title><main></main>", headers=POLICY)

    assert problems_with(public, "/", page) == ["/: it does not load"]


def test_a_script_that_is_empty_fails(public: ASGIApp) -> None:
    script = Response("", media_type="text/javascript", headers=POLICY)

    assert problems_with(public, "/static/app.js", script) == ["/static/app.js: it does not load"]


@pytest.mark.parametrize("path", ["/api/health", "/api/catalog", FIRST_SAMPLE, UPLOAD])
def test_an_answer_without_the_content_policy_fails(path: str, public: ASGIApp, url: str) -> None:
    method = "GET" if path in ("/api/health", "/api/catalog") else "POST"
    answer = httpx.request(method, url + path)
    assert "Content-Security-Policy" in answer.headers

    same = JSONResponse(answer.json(), answer.status_code)

    assert problems_with(public, path, same) == [f"{path}: no content policy"]


def test_a_server_that_never_listens_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tools.container_smoke.START_SECONDS", 0)

    (problem,) = wrong_answers("http://127.0.0.1:1", COMMIT)

    assert problem == "health: nothing answers"


# What the package has.

VENV = "opt/venv/lib/python3.12/site-packages"
PYTHON = "usr/local/lib/python3.12/site-packages"


@pytest.fixture
def image(tmp_path: Path) -> Path:
    """The files of an image that has nothing wrong."""
    for name in (
        "app/COMMIT",
        "app/app/__init__.py",
        "app/app/api/__pycache__/public.cpython-312.pyc",
        "app/app/api/public.py",
        "app/app/api/static/index.html",
        "app/app/api/static/app.js",
        "app/data/synthetic/corpus/nomina-004.pdf",
        "app/data/synthetic/corpus/nomina-030.xml",
        "app/data/synthetic/policy/politica-credito.md",
        "app/data/synthetic/policy/questions.json",
        "app/data/synthetic/policy/embeddings.jsonl",
        "app/data/synthetic/recordings/extraction.jsonl",
        "app/data/synthetic/recordings/policy-answers.jsonl",
        "opt/extensions/lambda-adapter",
        "opt/venv/pyvenv.cfg",
        f"{VENV}/__pycache__/typing_extensions.cpython-312.pyc",
        f"{VENV}/typing_extensions.py",
        f"{VENV}/typing_extensions-4.16.0.dist-info/METADATA",
        f"{VENV}/multipart/__init__.py",
        f"{VENV}/python_multipart/__init__.py",
        f"{PYTHON}/README.txt",
        f"{PYTHON}/pip/__init__.py",
        "usr/bin/test",
        "usr/share/perl5/Debconf/Element/Web/Note.pm",
        "root/.profile",
        "etc/passwd",
        ".dockerenv",
    ):
        add(tmp_path, name)
    for name, content in {
        f"{VENV}/typing_extensions-4.16.0.dist-info/RECORD": (
            "typing_extensions.py,sha256=x,1\ntyping_extensions-4.16.0.dist-info/RECORD,,\n"
        ),
        f"{VENV}/python_multipart-0.0.37.dist-info/RECORD": (
            "multipart/__init__.py,sha256=x,1\npython_multipart/__init__.py,sha256=x,1\n"
            "python_multipart-0.0.37.dist-info/RECORD,,\n"
        ),
        f"{PYTHON}/pip-25.0.1.dist-info/RECORD": (
            "../../../bin/pip,sha256=x,1\npip/__init__.py,,\npip-25.0.1.dist-info/RECORD,,\n"
        ),
    }.items():
        add(tmp_path, name, content)
    return tmp_path


def add(image: Path, name: str, content: str = "anything") -> None:
    path = image / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_the_files_of_the_public_package_have_nothing_wrong(image: Path) -> None:
    assert list(wrong_files(image)) == []


@pytest.mark.parametrize(
    "name",
    [
        "app/tests/web.py",
        "app/eval/record.py",
        "app/tools/container_smoke.py",
        "app/openspec/config.yaml",
        "app/README.md",
        "app/uv.lock",
        "app/app/notes.md",
        "app/app/api/static/notes.txt",
        "app/data/synthetic/manifest.json",
        "app/data/synthetic/recordings/spend-ledger.json",
        "app/data/synthetic/recordings/policy-trials.jsonl",
        "app/data/synthetic/policy/trial-questions.json",
        "app/.env",
        "app/.env.local",
        "app/.git/HEAD",
        "app/CLAUDE.local.md",
        "opt/copy/.git/HEAD",
        "root/.env",
        "tmp/spend-ledger.json",
        "root/CLAUDE.md",
        "usr/share/AGENTS.md",
        "usr/share/eval/record.py",
        f"{VENV}/tests/web.py",
        "var/lib/openspec/config.yaml",
        "root/notes.txt",
        "etc/NOTES.md",
        "root/notes/today",
        "usr/share/model.onnx",
        "root/.cache/model.safetensors",
        "srv/eval/record.py",
        "srv/notes.txt",
        "srv/anthropic/__init__.py",
        "home/me/anything",
        "opt/other/lambda-adapter",
        "anything",
    ],
)
def test_an_excluded_file_fails_wherever_it_is(name: str, image: Path) -> None:
    add(image, name)

    problems = list(wrong_files(image))

    assert problems
    assert all("excluded" in problem and problem.split(":")[0] in name for problem in problems)


@pytest.mark.parametrize("size", [1_000_000, 1_000_001])
def test_only_a_large_binary_file_is_a_model(size: int, image: Path) -> None:
    add(image, "usr/lib/weights.bin", "x" * size)

    expected = [] if size == 1_000_000 else ["usr/lib/weights.bin: excluded, it may be a model"]
    assert list(wrong_files(image)) == expected


@pytest.mark.parametrize("place", [VENV, PYTHON, "usr/lib/python3/dist-packages"])
@pytest.mark.parametrize(
    "name",
    [
        "anthropic/__init__.py",
        "openai/__init__.py",
        "google_genai/__init__.py",
        "aiobotocore/__init__.py",
        "torch/__init__.py",
        "six.py",
        "boto3-1.45.7-py3.12.egg-info/PKG-INFO",
        "boto3-1.45.7.dist-info/METADATA",
        "huggingface_hub-2.8.0.dist-info/METADATA",
    ],
)
def test_a_package_that_is_not_expected_fails(name: str, place: str, image: Path) -> None:
    """With the metadata of a package or without them."""
    add(image, f"{place}/{name}")

    assert list(wrong_files(image)) == [f"{place}/{name.split('/')[0]}: excluded package"]


def test_a_package_that_says_what_it_installs_is_not_expected_for_that(image: Path) -> None:
    add(image, f"{VENV}/boto3/__init__.py")
    add(image, f"{VENV}/boto3-1.45.7.dist-info/RECORD", "boto3/__init__.py,,\n")

    assert sorted(wrong_files(image)) == [
        f"{VENV}/boto3-1.45.7.dist-info: excluded package",
        f"{VENV}/boto3: excluded package",
    ]


@pytest.mark.parametrize("name", ["boto3.egg-info", "Reportlab-5.2.0.dist-info"])
def test_the_metadata_of_a_package_fail_outside_the_usual_directory_too(
    name: str, image: Path
) -> None:
    add(image, f"usr/share/target/{name}/PKG-INFO")

    assert list(wrong_files(image)) == [f"usr/share/target/{name}: excluded package"]


def test_the_expected_packages_are_those_that_the_lock_gives_to_the_image() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    needs = {package["name"]: package.get("dependencies", []) for package in lock["package"]}
    pending, found = ["llm-credito-nomina"], set[str]()
    while pending:
        for needed in needs[pending.pop()]:
            if needed["name"] not in found and "win32" not in needed.get("marker", ""):
                found.add(needed["name"])
                pending.append(needed["name"])

    assert len(found) == 18
    assert {*found, "pip"} == PACKAGES


@pytest.mark.parametrize("name", ["app/app/api/public.py", "opt/venv/pyvenv.cfg", "etc/profile"])
def test_a_key_fails_and_is_not_shown(name: str, image: Path) -> None:
    key = "-".join(["sk", "ant", "api03", "x_Y-9" * 6])
    add(image, name, f"KEY = '{key}'")

    (problem,) = wrong_files(image)

    assert problem == f"{name}: Anthropic API key"


def test_an_image_without_the_app_fails(tmp_path: Path) -> None:
    add(tmp_path, "etc/passwd")

    assert list(wrong_files(tmp_path)) == ["app: no file of the package"]


def test_the_key_formats_are_those_of_the_scan_of_the_repository() -> None:
    """The script goes alone into the container, so it has its own copy."""
    assert KEY_FORMATS == secret_scan.KEY_FORMATS
    assert inspect.getsource(keys_in) == inspect.getsource(secret_scan.keys_in)


def test_a_key_beside_a_zero_byte_fails(image: Path) -> None:
    add(image, "etc/environment", "AKIA" + "Q7" * 8 + "\0PATH=/x")

    assert list(wrong_files(image)) == ["etc/environment: AWS access key id"]


# The command.


def test_the_script_runs_from_the_standard_input_with_the_standard_library_only(
    url: str, image: Path
) -> None:
    def run(*arguments: str) -> subprocess.CompletedProcess[bytes]:
        command = [sys.executable, "-I", "-S", "-", "--url", url, *arguments]
        script = SCRIPT.read_bytes()
        return subprocess.run(command, input=script, capture_output=True, timeout=60)

    passed = run("--commit", COMMIT, "--root", str(image))
    failed = run("--commit", "f" * 40)

    assert (passed.returncode, passed.stderr) == (0, b"")
    assert (failed.returncode, failed.stderr) == (1, b"")
    assert failed.stdout.startswith(b"health: ")


def test_the_command_fails_for_the_files_too(
    url: str, image: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add(image, "app/.env")

    assert main(["--url", url, "--commit", COMMIT, "--root", str(image)]) == 1
    assert "app/.env: excluded" in capsys.readouterr().out
