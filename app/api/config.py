"""What the demo is started with. Only the entry point asks for a local mode."""

from dataclasses import dataclass

from app.settings import Mode

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


class ConfigRefused(Exception):
    """The demo must not start. The message is written to be shown to who started it."""


@dataclass(frozen=True, slots=True)
class DemoConfig:
    mode: Mode
    host: str


def demo_config(local: bool, host: str) -> DemoConfig:
    """Without `local` the demo is public, whatever the environment holds."""
    if not local:
        return DemoConfig(Mode.PUBLIC, host)
    if host not in LOOPBACK_HOSTS:
        raise ConfigRefused(
            "a local mode accepts connections from this machine only, "
            f"on 127.0.0.1, localhost or ::1, not on {host!r}"
        )
    return DemoConfig(Mode.LOCAL_REPLAY, host)
