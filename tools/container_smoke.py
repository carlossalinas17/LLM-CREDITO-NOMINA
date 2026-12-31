"""Check that a running image answers everything it lists and has nothing that it must not have.

CI pipes it into the container, which has no network:
`docker exec -i -u 0 demo python - --root / --url http://127.0.0.1:8080 --commit SHA < this file`.
Without `--root` it only sends requests, so it can also check a public address. It uses the standard
library only, and nothing of this repository, because neither is in the image.
"""

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any
from urllib.request import HTTPErrorProcessor, Request, build_opener

START_SECONDS = 30
ANSWER_SECONDS = 30

# Every file that may be in the image, so whatever is not expected is found.
_EXPECTED = re.compile(
    r"""
    app/COMMIT
    | app/app/(\w+/)*[\w.-]+\.pyc?
    | app/app/api/static/[\w-]+\.(html|css|js)
    | app/data/synthetic/corpus/nomina-\d{3}\.(pdf|xml)
    | app/data/synthetic/policy/(politica-credito\.md|questions\.json|embeddings\.jsonl)
    | app/data/synthetic/recordings/(extraction|policy-answers)\.jsonl
    | opt/(venv/.+ | extensions/lambda-adapter)
    | (etc|root|run|usr|var)/.+ | \.dockerenv  # the base image, and Docker
    """,
    re.VERBOSE,
)
# What must not be in any of those places either.
_EXCLUDED_NAME = re.compile(
    r"\.git|\.env(\..+)?|eval|tests|openspec|(spend-ledger|trial-questions)\.json"
    r"|policy-trials\.jsonl|(?i:(claude.*|agents|notes?)\.md|notes?\.txt|notes)"
    r"|.+\.(onnx|safetensors)"
)
_MODEL_BYTES = 1_000_000  # a `.bin` over this may be a model. The image has no `.bin` at all
# The packages of the image, and `pip`, which comes with Python. A test compares them with the lock.
# To refresh them: `uv export --no-default-groups --no-emit-project --no-hashes --no-annotate`.
PACKAGES = {
    *("annotated-doc", "annotated-types", "anyio", "click", "defusedxml", "fastapi", "h11", "idna"),
    *("opentelemetry-api", "pip", "pydantic", "pydantic-core", "pypdfium2", "python-multipart"),
    *("snowballstemmer", "starlette", "typing-extensions", "typing-inspection", "uvicorn"),
}
_VIRTUAL = {"dev", "proc", "sys"}

# A copy of the ones in `tools/secret_scan.py`. A test compares them.
KEY_FORMATS = {
    "AWS access key id": rb"(?<![A-Za-z0-9])A(KIA|BIA|CCA)[A-Z0-9]{16}(?![A-Za-z0-9])",
    "AWS temporary key id": rb"(?<![A-Za-z0-9])ASIA[A-Z0-9]{16}(?![A-Za-z0-9])",
    "AWS secret access key": rb"(?i:secret[ _-]?(access[ _-]?)?key)(?![A-Za-z0-9])(?s:.{0,40}?)"
    rb"(?<![A-Za-z0-9/+])(?![A-Za-z]{40})[A-Za-z0-9/+]{40}",
    "AWS session token": rb"(?i:session[ _-]?token)(?s:.{0,40}?)[A-Za-z0-9/+=]{100}",
    "Amazon Bedrock API key": rb"(?<![A-Za-z0-9])(ABSK|bedrock-api-key-)[A-Za-z0-9/+]{40}",
    "Anthropic API key": rb"sk-ant-[A-Za-z0-9_-]{20}",
}

# The type of each file of the page, and a text that it needs. The script starts from that element.
_PAGE = {
    "/": ("text/html", 'id="page"'),
    "/static/app.js": ("text/javascript", 'byId("page")'),
    "/static/app.css": ("text/css", ""),
}
# How many each list of the catalog has, the last part of the address of a result, and its fields.
_LISTED = {"samples": (6, "analysis"), "questions": (20, "answer")}
_FIELDS = {
    "samples": "origin document_id status receipt_reasons fields capacity model",
    "questions": "origin question_id outcome message answer citations model",
}
_FORM = (
    b'--b\r\nContent-Disposition: form-data; name="pdf"; filename="a.pdf"\r\n\r\n%PDF\r\n--b--\r\n'
)
_REFUSED = {
    "/api/receipts/analysis": (_FORM, "multipart/form-data; boundary=b"),
    "/api/questions/answer": (b'{"question": "?"}', "application/json"),
}

# The status, the headers and the JSON object of an answer. Of any other body, its `text`.
type _Answer = tuple[int, Any, dict[str, Any]]
_NOTHING: _Answer = (0, {}, {})


def keys_in(content: bytes) -> list[str]:
    """Name the kinds of key in a file. It is read without its zero bytes too, for UTF-16 text."""
    text = content + b"\n" * 50 + content.replace(b"\0", b"")  # too far apart to match as one
    return [name for name, pattern in KEY_FORMATS.items() if re.search(pattern, text)]


def _is_expected(metadata: str) -> bool:
    return metadata.split("-")[0].replace("_", "-") in PACKAGES


def _installed(directory: Path) -> set[str]:
    """List what the expected packages say that they have in a directory of packages."""
    names = {"README.txt", "__pycache__"}
    for record in directory.glob("*.dist-info/RECORD"):
        if _is_expected(record.parent.name):
            lines = record.read_text(encoding="utf-8").splitlines()
            names |= {re.split("[/,]", line)[0] for line in lines}
    return names


def wrong_files(root: Path) -> Iterator[str]:
    """Look at every file under `root`. A directory that cannot be read is an error."""
    for directory, names, files in os.walk(root, onerror=_stop):
        here = Path(directory).relative_to(root)
        if here == Path():
            names[:] = [name for name in names if name not in _VIRTUAL]
        has_packages = here.name in ("site-packages", "dist-packages")
        installed = _installed(root / here) if has_packages else {*names, *files}
        for name in [*names, *files]:
            path = (here / name).as_posix()
            is_metadata = name.endswith((".dist-info", ".egg-info"))
            if _EXCLUDED_NAME.fullmatch(name):
                yield f"{path}: excluded"
            elif name not in installed or (is_metadata and not _is_expected(name)):
                yield f"{path}: excluded package"
            elif name in files and not _EXPECTED.fullmatch(path):
                yield f"{path}: excluded"
        for name in files:
            if (root / here / name).is_file():  # not a socket, nor a link to nothing
                content = (root / here / name).read_bytes()
                if name.endswith(".bin") and len(content) > _MODEL_BYTES:
                    yield f"{(here / name).as_posix()}: excluded, it may be a model"
                yield from (f"{(here / name).as_posix()}: {key}" for key in keys_in(content))
    if not (root / "app/app/api/public.py").is_file():
        yield "app: no file of the package"


def _stop(error: OSError) -> None:
    raise error


def wrong_answers(url: str, commit: str, first_only: bool = False) -> Iterator[str]:
    """Ask for the page and for everything that is listed, or only for the first of each list."""
    started = time.monotonic()
    while (health := ask(url, "/api/health")) is None:
        if time.monotonic() - started > START_SECONDS:
            yield "health: nothing answers"
            return
        time.sleep(0.5)
    status, _, body = health
    headers = {"/api/health": health[1]}

    def answer_to(path: str, *content: Any) -> _Answer:
        """Ask twice if needed: an input is refused before it is read, which can cut the answer."""
        answer = ask(url, path, *content) or ask(url, path, *content) or _NOTHING
        headers[path] = answer[1]
        return answer

    if (status, body) != (200, {"status": "ok", "mode": "public", "commit": commit}):
        yield f"health: {status} {body}"
        return

    for path, (media_type, needed) in _PAGE.items():
        status, received, body = answer_to(path)
        loads = status == 200 and received.get("Content-Type", "").startswith(media_type)
        if not loads or needed not in body.get("text", ""):
            yield f"{path}: it does not load"

    status, _, catalog = answer_to("/api/catalog")
    offered = [catalog.get(name) for name in ("mode", "upload", "free_text")]
    if (status, offered) != (200, ["public", False, False]):
        yield f"catalog: {status} {offered}"
    for name, (expected, action) in _LISTED.items():
        listed = catalog.get(name) or []
        if len(listed) != expected:
            yield f"catalog: {len(listed)} {name}, not {expected}"
        for item in listed[:1] if first_only else listed:
            path = f"/api/{name}/{item['id']}/{action}"
            status, _, result = answer_to(path, b"")
            recorded = (result.get("origin") or {}).get("code") == "recorded"
            if status != 200 or result.keys() != set(_FIELDS[name].split()) or not recorded:
                yield f"{path}: not a recorded result"

    for path, (content, media_type) in _REFUSED.items():
        status, _, result = answer_to(path, content, media_type)
        if (status, result.get("code")) != (403, "public_demo"):
            yield f"{path}: not refused as the public demo does"

    for path, received in headers.items():
        if "Content-Security-Policy" not in received:
            yield f"{path}: no content policy"


class _AsItCame(HTTPErrorProcessor):
    """No redirect is followed, and an error is an answer like any other."""

    def http_response(self, request: Request, response: Any) -> Any:
        return response

    https_response = http_response


_OPENER = build_opener(_AsItCame)


def ask(
    url: str, path: str, content: bytes | None = None, media_type: str = "application/json"
) -> _Answer | None:
    """Send one request, a POST if it has `content`, and return None when nothing answers."""
    request = Request(url.rstrip("/") + path, content, {"Content-Type": media_type})
    try:
        with _OPENER.open(request, timeout=ANSWER_SECONDS) as response:
            status, headers, body = response.status, response.headers, response.read()
    except OSError:
        return None
    try:
        parsed = json.loads(body)
    except ValueError:
        parsed = {"text": body.decode(errors="replace")}
    return status, headers, parsed if isinstance(parsed, dict) else {}


def main(arguments: Sequence[str] | None = None) -> int:
    """Show what is wrong and return the exit code."""
    parser = argparse.ArgumentParser(description="Check a running demo.")
    parser.add_argument("--url", required=True, help="where it answers")
    parser.add_argument("--commit", required=True, help="the one it was built from")
    parser.add_argument("--root", type=Path, help="look at the files from this directory too")
    parser.add_argument("--first-only", action="store_true", help="ask for one of each list")
    options = parser.parse_args(arguments)

    problems = list(wrong_answers(options.url, options.commit, options.first_only))
    if options.root:
        problems += wrong_files(options.root)
    print("\n".join(problems) or "nothing is wrong")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
