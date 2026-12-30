"""Every error is a code and a fixed message in Spanish. No part of the input is repeated.

The handlers of the framework are replaced, because its validation error returns what was sent.
"""

from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.service import UnknownItem
from app.labels import ERROR_LABELS
from app.settings import ErrorCode

ERROR_STATUS = {
    ErrorCode.INVALID_REQUEST: 422,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.UNKNOWN_ITEM: 404,
    ErrorCode.INTERNAL_ERROR: 500,
}

# What the framework raises by itself. Its other errors are about a body that it cannot read.
_FRAMEWORK_ERRORS = {404: ErrorCode.NOT_FOUND, 405: ErrorCode.METHOD_NOT_ALLOWED}


def error_response(code: ErrorCode, headers: Mapping[str, str] | None = None) -> JSONResponse:
    body = {"code": code, "message": ERROR_LABELS[code]}
    return JSONResponse(body, ERROR_STATUS[code], headers)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(HTTPException, _framework_error)
    app.add_exception_handler(UnknownItem, _unknown_item)


async def _invalid_request(request: Request, error: Exception) -> JSONResponse:
    return error_response(ErrorCode.INVALID_REQUEST)


async def _unknown_item(request: Request, error: Exception) -> JSONResponse:
    return error_response(ErrorCode.UNKNOWN_ITEM)


async def _framework_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # the class it is installed for
    code = _FRAMEWORK_ERRORS.get(error.status_code, ErrorCode.INVALID_REQUEST)
    # The headers are the methods that the route allows.
    return error_response(code, error.headers)
