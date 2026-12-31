"""Every error is a code and a fixed message, and never a part of what was sent."""

from typing import Any

import pytest
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from app.api.errors import ERROR_STATUS, error_response, install_error_handlers
from app.labels import ERROR_LABELS
from app.settings import ErrorCode
from tests.web import send

RFC = "ZUQX850230AB4"  # synthetic
INVALID_REQUEST = {
    "code": "invalid_request",
    "message": "La solicitud no tiene el formato esperado.",
}


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str


@pytest.fixture
def app() -> FastAPI:
    """The handlers over a test-only route with a body."""
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/question")
    def ask(body: Question) -> str:
        return "asked"

    return app


@pytest.mark.parametrize("code", ErrorCode)
def test_the_body_of_an_error_has_its_code_and_its_fixed_message_only(code: ErrorCode) -> None:
    async def app(scope: Any, receive: Any, sender: Any) -> None:
        await error_response(code)(scope, receive, sender)

    response = send(app, "GET", "/")

    assert response.json() == {"code": code.value, "message": ERROR_LABELS[code]}
    assert response.status_code == ERROR_STATUS[code]


def test_every_code_has_its_status() -> None:
    assert ERROR_STATUS == {
        "invalid_request": 422,
        "not_found": 404,
        "method_not_allowed": 405,
        "unknown_item": 404,
        "public_demo": 403,
        "forbidden_request": 403,
        "too_large": 413,
        "pdf_too_large": 413,
        "xml_too_large": 413,
        "too_many_pages": 422,
        "question_length": 422,
        "question_too_long_for_model": 422,
        "input_too_long": 422,
        "no_recording": 409,
        "call_cap_reached": 429,
        "budget_reached": 429,
        "embedding_model_missing": 503,
        "live_call_failed": 502,
        "not_ready": 503,
        "internal_error": 500,
    }
    assert set(ERROR_STATUS) == set(ErrorCode)


@pytest.mark.parametrize(
    "content",
    [
        pytest.param({"json": {"question": [RFC]}}, id="wrong type"),
        pytest.param({"json": {"question": "¿?", RFC: RFC}}, id="unknown field"),
        pytest.param({"json": RFC}, id="not an object"),
        pytest.param({"content": f'{{"question": "{RFC}'.encode()}, id="no content type"),
        pytest.param(
            {
                "content": f'{{"question": "{RFC}'.encode(),
                "headers": {"content-type": "application/json"},
            },
            id="malformed JSON",
        ),
        pytest.param(
            {
                "content": f'{{"question": "{RFC}'.encode() + b'\xff"}',
                "headers": {"content-type": "application/json"},
            },
            id="not UTF-8",
        ),
    ],
)
def test_an_invalid_request_does_not_get_back_what_it_sent(
    content: dict[str, Any], app: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = send(app, "POST", "/question", **content)

    assert (response.status_code, response.json()) == (422, INVALID_REQUEST)
    assert RFC not in str(response.headers)
    assert RFC not in logs.text


def test_a_valid_request_reaches_the_route(app: FastAPI) -> None:
    assert send(app, "POST", "/question", json={"question": RFC}).json() == "asked"


def test_an_unknown_address_is_not_repeated(app: FastAPI) -> None:
    response = send(app, "GET", f"/{RFC}?question={RFC}")

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "La dirección solicitada no existe."}


def test_a_method_that_is_not_allowed_says_which_one_is(app: FastAPI) -> None:
    response = send(app, "GET", f"/question?question={RFC}")

    assert response.status_code == 405
    assert response.json() == {
        "code": "method_not_allowed",
        "message": "Esta dirección no acepta ese tipo de solicitud.",
    }
    assert response.headers["allow"] == "POST"
