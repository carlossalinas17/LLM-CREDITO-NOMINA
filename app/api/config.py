"""What the demo is started with. Only the entry point asks for a local mode."""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.composition import Approval, RunNotApproved, approve
from app.settings import COMMIT_FILE, Mode, Provider

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
NO_COMMIT = "unknown"


class ConfigRefused(Exception):
    """The demo must not start. The message is written to be shown to who started it."""


@dataclass(frozen=True, slots=True)
class DemoConfig:
    mode: Mode
    host: str
    approval: Approval | None = None  # only the live mode has one


def demo_config(local: bool, live: bool, host: str, environment: Mapping[str, str]) -> DemoConfig:
    """Without `local` the demo is public, whatever the environment holds.

    The environment is read only when `live` asks for real calls, and only to confirm them.
    """
    if live and not local:
        raise ConfigRefused("the public demo makes no real calls: --live also needs --local")
    if not local:
        return DemoConfig(Mode.PUBLIC, host)
    if host not in LOOPBACK_HOSTS:
        raise ConfigRefused(
            "a local mode accepts connections from this machine only, "
            f"on 127.0.0.1, localhost or ::1, not on {host!r}"
        )
    if not live:
        return DemoConfig(Mode.LOCAL_REPLAY, host)
    try:
        approval = approve(Provider.ANTHROPIC, live, "", environment)
    except RunNotApproved as refused:
        raise ConfigRefused(str(refused)) from None
    return DemoConfig(Mode.LOCAL_LIVE, host, approval)


def package_commit(path: Path = COMMIT_FILE) -> str:
    """The commit that the image was built from. The file is shown to anyone who asks, so nothing
    else that it could have is returned."""
    try:
        commit = path.read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return NO_COMMIT
    return commit if re.fullmatch(r"[0-9a-f]{40}", commit) else NO_COMMIT


def show_the_log_of_the_app() -> None:
    """Leave out the libraries: the one that reads a form logs characters of what was sent, and
    the one of the provider can log a whole request."""
    handler = logging.StreamHandler()
    handler.addFilter(logging.Filter("app"))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", handlers=[handler])
