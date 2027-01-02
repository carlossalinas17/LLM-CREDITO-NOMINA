"""The web application of the demo: its routes, and what is logged about a request."""

import logging
import re
from html import escape
from http import HTTPMethod
from pathlib import Path
from string import Template
from time import perf_counter

from fastapi import Depends, FastAPI, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.telemetry import TelemetryConfig
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.config import NO_COMMIT
from app.api.errors import error_response, install_error_handlers
from app.api.limits import BodyLimit
from app.api.presenters import present_answer, present_catalog, present_receipt
from app.api.schemas import (
    CatalogResult,
    HealthResult,
    PolicyResult,
    QuestionRequest,
    ReceiptResult,
)
from app.api.service import DemoService, RequestRefused
from app.labels import ERROR_LABELS
from app.settings import MAX_BODY_BYTES, MAX_UPLOAD_BODY_BYTES, ErrorCode, Mode

_LOG = logging.getLogger(__name__)

_UPLOAD_PATH = "/api/receipts/analysis"
_QUESTION_PATH = "/api/questions/answer"

_STATIC = Path(__file__).parent / "static"
# The only files that are served, with their type: the system can give a wrong one to a `.js`.
_ASSETS = {"app.css": "text/css", "app.js": "text/javascript"}
# The mark in the page where each one goes in a local mode.
_LOCAL_CONTROLS = {
    "<!-- local controls -->": "local-controls.html",
    "<!-- local question -->": "local-question.html",
}

# Nothing of another site and nothing inline, so markup that got into the page would run nothing.
_CONTENT_POLICY = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"

# How a client names this machine in the `Host` header.
_THIS_MACHINE = re.compile(r"(127\.0\.0\.1|localhost|\[::1\])(:\d+)?", re.IGNORECASE)

# The framework would send the URL of a request, with its query, and the message of an error to
# any collector that the environment or another package configures.
_NO_TELEMETRY: TelemetryConfig = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "auto_configure": False,
}


class RequestLog:
    """Log one line per request, and answer any error that nothing else handled. Every response
    goes through here, so each one gets the content policy.

    It has to be the outermost middleware. An error that gets past it reaches the server, which
    logs its message and its traceback, and those can hold data of a receipt.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        status: int | None = None

        async def send_and_note(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["Content-Security-Policy"] = _CONTENT_POLICY
            await send(message)

        started = perf_counter()
        try:
            await self._app(scope, receive, send_and_note)
        except Exception as error:
            _LOG.error("unexpected error: %s", type(error).__name__)
            if status is None:  # a response that has started cannot be replaced
                await error_response(ErrorCode.INTERNAL_ERROR)(scope, receive, send_and_note)
        elapsed_ms = round((perf_counter() - started) * 1000)
        _LOG.info("%s %s %s %d ms", _method(scope), _route(scope), status, elapsed_ms)


def _method(scope: Scope) -> str:
    """A client can send any word as the method, so only the standard ones are logged."""
    method: str = scope["method"]
    return method if method in HTTPMethod.__members__ else "unknown"


def _route(scope: Scope) -> str:
    """The template of the route, never the path: that is what the client wrote."""
    return getattr(scope.get("route"), "path", "unknown")


def _from_the_page(request: Request) -> None:
    """Refuse what the page of another site sends to a local mode through the browser.

    A form cannot set the header, and a script would need a permission that nothing here gives. A
    site that points its own name to this machine is found by the `Host` header.
    """
    is_here = _THIS_MACHINE.fullmatch(request.headers.get("host", ""))
    if not is_here or request.headers.get("x-requested-with") != "nomina-demo":
        raise RequestRefused(ErrorCode.FORBIDDEN_REQUEST)


def _page(mode: Mode) -> str:
    """The page. The controls of a local mode are not hidden in public: they are not in it."""
    page = (_STATIC / "index.html").read_text(encoding="utf-8")
    codes = (ErrorCode.PDF_TOO_LARGE, ErrorCode.XML_TOO_LARGE)
    messages = {code.value: escape(ERROR_LABELS[code]) for code in codes}
    for mark, name in _LOCAL_CONTROLS.items():
        controls = ""
        if mode is not Mode.PUBLIC:
            template = Template((_STATIC / name).read_text(encoding="utf-8"))
            controls = template.substitute(messages)
        page = page.replace(mark, controls)
    return page


def create_app(service: DemoService | None, mode: Mode, commit: str = NO_COMMIT) -> FastAPI:
    """Build the app. No route declares a query parameter, so a question in a URL is not read.

    Without a service, because its data is not valid, the page still loads and every route of the
    API says that the demo is not ready.
    """
    app = FastAPI(
        openapi_url=None,  # nor the pages of documentation, which load scripts of another site
        redirect_slashes=False,  # a redirect repeats the URL
        telemetry=_NO_TELEMETRY,
    )
    install_error_handlers(app)
    app.add_middleware(
        BodyLimit, default=MAX_BODY_BYTES, by_path={_UPLOAD_PATH: MAX_UPLOAD_BODY_BYTES}
    )
    app.add_middleware(RequestLog)  # the last one is the outermost

    page = _page(mode)
    assets = {name: (_STATIC / name).read_bytes() for name in _ASSETS}

    @app.get("/")
    def show_page() -> HTMLResponse:
        return HTMLResponse(page)

    @app.get("/static/{name}")
    def show_asset(name: str) -> Response:
        """Always the whole file: `FileResponse` has its own errors, in English, for a `Range`."""
        if name not in assets:
            raise HTTPException(404)
        return Response(assets[name], media_type=_ASSETS[name])

    if service is None:

        @app.api_route("/api/{path:path}", methods=list(HTTPMethod))
        def not_ready() -> None:
            raise RequestRefused(ErrorCode.NOT_READY)

        return app

    @app.get("/api/health")
    def health() -> HealthResult:
        """Whoever builds the service checks its data first, so here there is nothing to check."""
        return HealthResult(mode=mode, commit=commit)

    # Not `async`: an analysis would stop every other request, so each one runs in a thread.
    @app.get("/api/catalog")
    def catalog() -> CatalogResult:
        return present_catalog(mode, service.questions)

    @app.post("/api/samples/{sample_id}/analysis")
    def analyze_sample(sample_id: str) -> ReceiptResult:
        return present_receipt(*service.analyze_sample(sample_id))

    @app.post("/api/questions/{question_id}/answer")
    def answer_listed(question_id: str) -> PolicyResult:
        return present_answer(*service.answer_listed(question_id))

    if mode is Mode.PUBLIC:
        # It declares no body, so the framework answers without reading what was sent.
        @app.post(_UPLOAD_PATH)
        @app.post(_QUESTION_PATH)
        def refuse_input() -> None:
            raise RequestRefused(ErrorCode.PUBLIC_DEMO)
    else:

        @app.post(_UPLOAD_PATH, dependencies=[Depends(_from_the_page)])
        def analyze_upload(pdf: UploadFile, xml: UploadFile | None = None) -> ReceiptResult:
            reference = None if xml is None else xml.file.read()
            return present_receipt(*service.analyze_upload(pdf.file.read(), reference))

        @app.post(_QUESTION_PATH, dependencies=[Depends(_from_the_page)])
        def answer_free(asked: QuestionRequest) -> PolicyResult:
            return present_answer(*service.answer_free(asked.question))

    return app
