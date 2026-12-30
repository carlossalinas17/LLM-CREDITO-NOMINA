"""Run the demo on this machine.

`python -m app.api` starts the public demo, which answers from the committed recordings.
`python -m app.api --local` also accepts a receipt, and answers when it has a recording.
"""

import argparse
import logging
import sys
from collections.abc import Sequence

import uvicorn

from app.api.app import create_app
from app.api.config import LOOPBACK_HOSTS, ConfigRefused, demo_config
from app.api.service import SamplesMissing, demo_service
from app.settings import DATA_DIR


def main(arguments: Sequence[str] | None = None) -> int:
    """Serve until it is stopped, and return the exit code."""
    options = _parser().parse_args(arguments)
    try:
        config = demo_config(options.local, options.host)
        service = demo_service(DATA_DIR)
    except (ConfigRefused, SamplesMissing) as refused:
        print(f"error: {refused}", file=sys.stderr)
        return 1
    _show_the_log_of_the_app()
    app = create_app(service, config.mode)
    # The access log of the server prints the URL of a request, with its query. Without `workers`,
    # the server reads WEB_CONCURRENCY, and more than one process does not work with this app.
    uvicorn.run(app, host=config.host, port=options.port, access_log=False, workers=1)
    return 0


def _show_the_log_of_the_app() -> None:
    """Leave out the libraries: the one that reads a form logs characters of what was sent."""
    handler = logging.StreamHandler()
    handler.addFilter(logging.Filter("app"))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", handlers=[handler])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.api")
    parser.add_argument(
        "--local", action="store_true", help="accept receipts, from this machine only"
    )
    parser.add_argument(
        "--host", default=LOOPBACK_HOSTS[0], help="address to listen on (default: %(default)s)"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="port to listen on (default: %(default)s)"
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
