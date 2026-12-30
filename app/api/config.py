"""What the demo is started with. Only the entry point asks for a local mode."""

from collections.abc import Mapping
from dataclasses import dataclass

from app.composition import Approval, RunNotApproved, approve
from app.settings import Mode, Provider

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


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
