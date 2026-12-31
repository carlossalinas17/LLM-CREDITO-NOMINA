"""Every error is a code and a fixed message in Spanish. No part of the input is repeated.

The handlers of the framework are replaced, because its validation error returns what was sent.
"""

from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.service import RequestRefused
from app.labels import ERROR_LABELS
from app.settings import ErrorCode

ERROR_STATUS = {
    ErrorCode.INVALID_REQUEST: 422,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.UNKNOWN_ITEM: 404,
    ErrorCode.PUBLIC_DEMO: 403,
    ErrorCode.FORBIDDEN_REQUEST: 403,
    ErrorCode.TOO_LARGE: 413,
    ErrorCode.PDF_TOO_LARGE: 413,
    ErrorCode.XML_TOO_LARGE: 413,
    ErrorCode.TOO_MANY_PAGES: 422,
    ErrorCode.QUESTION_LENGTH: 422,
    ErrorCode.QUESTION_TOO_LONG_FOR_MODEL: 422,
    ErrorCode.INPUT_TOO_LONG: 422,
    ErrorCode.NO_RECORDING: 409,
    ErrorCode.CALL_CAP_REACHED: 429,
    ErrorCode.BUDGET_REACHED: 429,
    ErrorCode.EMBEDDING_MODEL_MISSING: 503,
    ErrorCode.LIVE_CALL_FAILED: 502,
    ErrorCode.NOT_READY: 503,
    ErrorCode.INTERNAL_ERROR: 500,
}

# What the framework and the limit of the body raise. Any other is about a body that cannot be read.
_HTTP_ERRORS = {
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    413: ErrorCode.TOO_LARGE,
}


def error_response(code: ErrorCode, headers: Mapping[str, str] | None = None) -> JSONResponse:
    body = {"code": code, "message": ERROR_LABELS[code]}
    return JSONResponse(body, ERROR_STATUS[code], headers)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(HTTPException, _framework_error)
    app.add_exception_handler(RequestRefused, _refused)


async def _invalid_request(request: Request, error: Exception) -> JSONResponse:
    return error_response(ErrorCode.INVALID_REQUEST)


async def _refused(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestRefused)  # the class it is installed for
    return error_response(error.code)


async def _framework_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # the class it is installed for
    code = _HTTP_ERRORS.get(error.status_code, ErrorCode.INVALID_REQUEST)
    # The headers are the methods that the route allows.
    return error_response(code, error.headers)
