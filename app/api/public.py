"""What the image serves: `uvicorn app.api.public:app`.

It is always the public demo. Nothing here reads the environment, so no variable can add an upload,
a free question or a real call.
"""

import logging
from pathlib import Path

from fastapi import FastAPI

from app.api.app import create_app
from app.api.config import package_commit, show_the_log_of_the_app
from app.api.service import DemoService, demo_service
from app.settings import COMMIT_FILE, DATA_DIR, Mode

_LOG = logging.getLogger(__name__)


def public_app(data_dir: Path = DATA_DIR, commit_file: Path = COMMIT_FILE) -> FastAPI:
    """Without valid data the app still starts, and answers that it is not ready."""
    service: DemoService | None = None
    try:
        checked = demo_service(data_dir)
        checked.self_check()
        service = checked
    except Exception as error:
        # Only the type: a message could repeat a part of a data file.
        _LOG.error("the demo is not ready: %s", type(error).__name__)
    return create_app(service, Mode.PUBLIC, package_commit(commit_file))


show_the_log_of_the_app()  # the server only shows its own
app = public_app()
