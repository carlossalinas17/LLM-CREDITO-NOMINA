"""No tracked file has a key of AWS or Anthropic. The keys here are built when the tests run, so
this file has none either."""

import subprocess
import sys
from pathlib import Path

import pytest

from tools.secret_scan import keys_in

SCRIPT = Path(__file__).parents[3] / "tools" / "secret_scan.py"

SECRET = "aB3/+" * 8
KEYS = {
    "AWS access key id": "AKIA" + "Q7" * 8,
    "AWS temporary key id": "ASIA" + "Q7" * 8,
    "AWS secret access key": "aws_secret_access_key = " + SECRET,
    "AWS session token": "aws_session_token = " + "aB3/+" * 40 + "==",
    "Amazon Bedrock API key": "ABSK" + "aB3/+" * 20 + "=",
    "Anthropic API key": "-".join(["sk", "ant", "api03", "x_Y-9" * 6]),
}


def scan(names: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """The command as CI runs it, with the names that `git ls-files -z` writes."""
    return subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPT)],
        input=names,
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )


@pytest.mark.parametrize("name", KEYS)
@pytest.mark.parametrize("around", ["{}", 'KEY="{}"\n', "first\n\t{}, last"])
def test_a_key_is_found_wherever_it_is_in_a_file(name: str, around: str) -> None:
    assert keys_in(around.format(KEYS[name]).encode()) == [name]


@pytest.mark.parametrize(
    "assignment",
    [
        '"SecretAccessKey": "{}"',
        "AWS_SECRET_ACCESS_KEY={}",
        "secretAccessKey: '{}'",
        'os.environ["AWS_SECRET_ACCESS_KEY"] = "{}"',
        'aws_secret_access_key: str = "{}"',
        "<SecretAccessKey>{}</SecretAccessKey>",
        "secret-access-key: {}",
        "Secret access key: {}",
        "AWS_SECRET_KEY={}",
        r"{{\"aws_secret_access_key\": \"{}\"}}",
        "aws configure set aws_secret_access_key {}",
        "SecretAccessKey:\n    {}",
        "AWS_SECRET_ACCESS_KEY\0{}\0PATH=/x",
    ],
)
def test_a_secret_key_is_found_by_the_name_beside_it(assignment: str) -> None:
    """It has no prefix of its own: alone, it cannot be told from a hash."""
    assert keys_in(assignment.format(SECRET).encode()) == ["AWS secret access key"]
    assert keys_in(SECRET.encode()) == []


@pytest.mark.parametrize("assignment", ['"SessionToken": "{}"', "<SessionToken>{}<", "{}"])
def test_a_session_token_is_found_by_the_name_beside_it(assignment: str) -> None:
    found = keys_in(assignment.format("aB3/+" * 40).encode())

    assert found == (["AWS session token"] if len(assignment) > 2 else [])


@pytest.mark.parametrize("prefix", ["ABIA", "ACCA"])
def test_the_other_access_keys_are_found(prefix: str) -> None:
    assert keys_in((prefix + "Q7" * 8).encode()) == ["AWS access key id"]


def test_the_short_term_key_of_bedrock_is_found() -> None:
    key = "-".join(["bedrock", "api", "key", "aB3x" * 20])

    assert keys_in(key.encode()) == ["Amazon Bedrock API key"]


def test_a_key_is_found_in_a_file_that_powershell_wrote() -> None:
    assert keys_in(KEYS["AWS access key id"].encode("utf-16")) == ["AWS access key id"]


@pytest.mark.parametrize("around", ["{}\0PATH=/x", "HOME\0{}", "a\0{}\0b"])
@pytest.mark.parametrize("name", ["AWS access key id", "AWS temporary key id"])
def test_a_key_beside_a_zero_byte_is_found(name: str, around: str) -> None:
    """Without the zero, the key would be part of a longer word."""
    assert keys_in(around.format(KEYS[name]).encode()) == [name]


@pytest.mark.parametrize(
    "clean",
    [
        "",
        "The key is read from ANTHROPIC_API_KEY, and AWS_SECRET_ACCESS_KEY is not used.",
        "sha256:" + "0a1b2c3d" * 8,
        "AKIA is a prefix, and so is sk-ant-",
        "X" + "AKIA" + "Q7" * 8,  # part of a longer word
        "AKIA" + "Q7" * 9,
        "aws_secret_access_key = ${SECRET}",
        "aws_secret_access_key = " + "aB3/+" * 7,  # shorter than a key
        "The secret access key is not here, and what follows it is far from it: " + SECRET,
        "session_token = " + "aB3/+" * 8,  # shorter than a token
        # The names inside two programs of the base image, one after the other.
        "secret key is " + "malformedTrustRawUserIDUserAttribute" * 2,
        "secretkey" + "flistxattr__nss_next2__" + "fseeko64wcscpycfsetispeed" * 2,
        "ABSK is a prefix, and so is bedrock-api-key-",
        "X" + "ABSK" + "aB3/+" * 20,
    ],
)
def test_text_without_a_key_passes(clean: str) -> None:
    assert keys_in(clean.encode()) == []


def test_the_command_names_the_file_and_the_kind_of_key_but_not_the_key(tmp_path: Path) -> None:
    key = KEYS["Anthropic API key"]
    (tmp_path / "clean.txt").write_text("nothing", encoding="utf-8")
    (tmp_path / "my notes.env").write_text(f"KEY={key}", encoding="utf-8")

    result = scan("clean.txt\0my notes.env\0", tmp_path)

    assert result.returncode == 1
    assert "my notes.env: Anthropic API key" in result.stdout
    assert "clean.txt" not in result.stdout
    assert key not in result.stdout + result.stderr


@pytest.mark.parametrize("position", [0, 1, 2])
def test_the_command_checks_every_file_of_the_list(position: int, tmp_path: Path) -> None:
    names = ["a.txt", "b.txt", "c.txt"]
    for name in names:
        (tmp_path / name).write_text("nothing", encoding="utf-8")
    (tmp_path / names[position]).write_text(KEYS["AWS access key id"], encoding="utf-8")

    result = scan("\0".join(names) + "\0", tmp_path)

    assert (result.returncode, result.stdout) == (1, f"{names[position]}: AWS access key id\n")


@pytest.mark.parametrize("position", [0, 1])
def test_the_command_fails_for_a_file_that_it_cannot_read(position: int, tmp_path: Path) -> None:
    (tmp_path / "clean.txt").write_text("what it says", encoding="utf-8")
    names = ["clean.txt"]
    names.insert(position, "gone.txt")

    result = scan("\0".join(names) + "\0", tmp_path)

    assert (result.returncode, result.stdout) == (1, "gone.txt: it cannot be read\n")
    assert result.stderr == ""


def test_the_command_passes_when_no_file_has_a_key(tmp_path: Path) -> None:
    (tmp_path / "clean.txt").write_text("nothing", encoding="utf-8")

    result = scan("clean.txt\0", tmp_path)

    assert (result.returncode, result.stdout) == (0, "1 files, no key\n")


def test_the_command_fails_when_it_gets_no_file(tmp_path: Path) -> None:
    """A list that failed is empty too, and nothing would have been checked."""
    assert scan("", tmp_path).returncode == 1


def test_no_tracked_file_has_a_key() -> None:
    """The same check as in CI, over this checkout."""
    root = SCRIPT.parents[1]
    names = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, encoding="utf-8", check=True
    ).stdout

    result = scan(names, root)

    assert result.returncode == 0, result.stdout + result.stderr
