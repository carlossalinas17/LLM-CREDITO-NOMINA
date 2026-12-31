"""What the image serves: always the public demo, whatever is in the environment."""

import shutil
import sys
from pathlib import Path

import httpx
import pytest

from app.api.public import public_app
from app.settings import DATA_DIR, Mode
from tests.web import send, serving

COMMIT = "0123456789abcdef0123456789abcdef01234567"
SERVER = [sys.executable, "-m", "uvicorn", "app.api.public:app", "--port", "0", "--no-access-log"]
# Everything that somebody could set to ask for more than the public demo.
WIDENED = {
    "ANTHROPIC_API_KEY": "synthetic-key",
    "NOMINA_ALLOW_SPEND": "1",
    "NOMINA_MODE": "local_live",
    "MODE": "local_live",
    "COMMIT": "f" * 40,
}


@pytest.fixture
def commit_file(tmp_path: Path) -> Path:
    (tmp_path / "COMMIT").write_text(COMMIT, encoding="ascii")
    return tmp_path / "COMMIT"


@pytest.fixture
def package(data_dir: Path, tmp_path: Path) -> Path:
    """The files of the image: the app, its data and its commit."""
    root = tmp_path / "package"
    ignored = shutil.ignore_patterns("__pycache__")
    shutil.copytree(DATA_DIR.parents[1] / "app", root / "app", ignore=ignored)
    shutil.copytree(data_dir, root / "data" / "synthetic")
    (root / "COMMIT").write_text(COMMIT, encoding="ascii")
    return root


def test_the_environment_does_not_widen_the_public_demo(
    data_dir: Path, commit_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in WIDENED.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("app.api.service.page_count", lambda _: pytest.fail("it was read"))
    monkeypatch.setattr("app.composition.anthropic_client", lambda: pytest.fail("it was built"))
    pdf = (data_dir / "corpus" / "nomina-004.pdf").read_bytes()

    app = public_app(data_dir, commit_file)
    health = send(app, "GET", "/api/health")
    upload = send(app, "POST", "/api/receipts/analysis", files={"pdf": ("a.pdf", pdf)})
    question = send(app, "POST", "/api/questions/answer", json={"question": "¿Cuál es el tope?"})

    assert health.json() == {"status": "ok", "mode": Mode.PUBLIC.value, "commit": COMMIT}
    assert (upload.status_code, upload.json()["code"]) == (403, "public_demo")
    assert (question.status_code, question.json()["code"]) == (403, "public_demo")


@pytest.mark.parametrize("missing", ["corpus", "recordings", "policy"])
def test_an_image_without_its_data_answers_that_it_is_not_ready(
    missing: str,
    data_dir: Path,
    tmp_path: Path,
    commit_file: Path,
    logs: pytest.LogCaptureFixture,
) -> None:
    data = shutil.copytree(data_dir, tmp_path / "data")
    shutil.rmtree(data / missing)

    app = public_app(data, commit_file)

    for path in ("/api/health", "/api/catalog"):
        response = send(app, "GET", path)
        assert (response.status_code, response.json()["code"]) == (503, "not_ready")
    assert "the demo is not ready: " in logs.text
    assert str(tmp_path) not in logs.text


def test_recordings_that_cannot_be_parsed_are_not_shown(
    data_dir: Path, tmp_path: Path, commit_file: Path, logs: pytest.LogCaptureFixture
) -> None:
    data = shutil.copytree(data_dir, tmp_path / "data")
    (data / "recordings" / "extraction.jsonl").write_text("ZUQX850230AB4", encoding="utf-8")

    response = send(public_app(data, commit_file), "GET", "/api/health")

    assert response.status_code == 503
    assert "ZUQX" not in response.text + logs.text


# The same command as in the image, in its own process.


def test_the_server_of_the_image_answers_with_a_recording_and_logs_the_request(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in WIDENED.items():
        monkeypatch.setenv(name, value)

    with serving(SERVER, package) as demo:
        health = httpx.get(f"{demo.address}/api/health?question=plazo")
        sample = httpx.post(f"{demo.address}/api/samples/nomina-004/analysis")
        upload = httpx.post(f"{demo.address}/api/receipts/analysis", files={"pdf": b"%PDF"})

    assert health.json() == {"status": "ok", "mode": "public", "commit": COMMIT}
    assert (sample.status_code, sample.json()["origin"]["code"]) == (200, "recorded")
    assert upload.status_code == 403
    assert "INFO: GET /api/health 200" in demo.output
    assert "plazo" not in demo.output
    assert "synthetic-key" not in demo.output


def test_the_server_of_an_image_without_samples_starts_and_is_not_ready(package: Path) -> None:
    shutil.rmtree(package / "data" / "synthetic" / "corpus")

    with serving(SERVER, package) as demo:
        page = httpx.get(demo.address)
        health = httpx.get(f"{demo.address}/api/health")

    assert (page.status_code, health.status_code) == (200, 503)
    assert "ERROR: the demo is not ready: SamplesMissing" in demo.output
    assert "Traceback" not in demo.output
