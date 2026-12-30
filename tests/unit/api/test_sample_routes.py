"""The sample receipts over HTTP, answered with the committed recordings."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from app.api.app import create_app
from app.api.service import demo_service
from app.settings import DATA_DIR, Mode
from tests.web import send

RFC = "ZUQX850230AB4"  # synthetic
SAMPLES = [
    {"id": "nomina-004", "label": "Recibo correcto con un préstamo vigente"},
    {"id": "nomina-001", "label": "Recibo correcto sin préstamos"},
    {"id": "nomina-022", "label": "Nómina extraordinaria"},
    {"id": "nomina-025", "label": "Neto a pagar alterado"},
    {"id": "nomina-026", "label": "RFC con dígito verificador incorrecto"},
    {"id": "nomina-030", "label": "Recibo que cuadra, pero no coincide con su XML"},
]
QUESTIONS = json.loads((DATA_DIR / "policy" / "questions.json").read_text(encoding="utf-8"))


@pytest.fixture
def app(data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), Mode.PUBLIC)


def analysis_of(sample_id: str, app: FastAPI) -> dict[str, Any]:
    response = send(app, "POST", f"/api/samples/{sample_id}/analysis")
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


def reasons_of(result: dict[str, Any]) -> dict[str | None, list[str]]:
    """The codes of each field in review, and under None those of the whole receipt."""
    reasons: dict[str | None, list[str]] = {
        field["name"]: [reason["code"] for reason in field["decision"]["reasons"]]
        for field in result["fields"]
        if field["decision"]["status"] == "in_review"
    }
    if result["receipt_reasons"]:
        reasons[None] = [reason["code"] for reason in result["receipt_reasons"]]
    return reasons


def field_of(result: dict[str, Any], name: str) -> dict[str, Any]:
    (field,) = [field for field in result["fields"] if field["name"] == name]
    return dict(field)


def test_the_catalog_of_the_public_demo_lists_the_samples_and_offers_no_upload(
    app: FastAPI,
) -> None:
    response = send(app, "GET", "/api/catalog")

    assert response.status_code == 200
    assert response.json() == {
        "mode": "public",
        "mode_label": "Demo pública con respuestas grabadas",
        "upload": False,
        "free_text": False,
        "limits": {
            "pdf_bytes": 5_242_880,
            "pdf_pages": 5,
            "xml_bytes": 1_048_576,
            "question_chars": 300,
        },
        "samples": SAMPLES,
        "questions": [{"id": listed["id"], "text": listed["text"]} for listed in QUESTIONS],
    }


@pytest.mark.parametrize(
    ("mode", "label"),
    [
        (Mode.LOCAL_REPLAY, "Modo local con respuestas grabadas"),
        (Mode.LOCAL_LIVE, "Modo local con llamadas reales al modelo"),
    ],
)
def test_the_catalog_of_a_local_mode_offers_an_upload_and_a_question(
    mode: Mode, label: str, data_dir: Path
) -> None:
    catalog = send(create_app(demo_service(data_dir), mode), "GET", "/api/catalog").json()

    assert (catalog["mode"], catalog["mode_label"]) == (mode.value, label)
    assert (catalog["upload"], catalog["free_text"]) == (True, True)
    assert catalog["samples"] == SAMPLES


def test_every_listed_sample_has_a_recorded_result(app: FastAPI) -> None:
    listed = [sample["id"] for sample in send(app, "GET", "/api/catalog").json()["samples"]]

    results = {sample_id: analysis_of(sample_id, app) for sample_id in listed}

    recorded = {"code": "recorded", "label": "Respuesta grabada"}
    assert [result["origin"] for result in results.values()] == [recorded] * 6
    assert {result["model"]["model_id"] for result in results.values()} == {"claude-haiku-5-5"}
    assert len({result["document_id"] for result in results.values()}) == 6


@pytest.mark.parametrize(
    ("sample_id", "reasons", "capacity"),
    [
        ("nomina-004", {}, "calculated"),
        ("nomina-001", {}, "calculated"),
        ("nomina-022", {None: ["extraordinary_payroll"]}, "withheld"),
        (
            "nomina-025",
            {
                "total_earnings": ["net_pay_mismatch"],
                "total_deductions": ["net_pay_mismatch"],
                "net_pay": ["net_pay_mismatch"],
                "total_other_payments": ["net_pay_mismatch"],
            },
            "withheld",
        ),
        ("nomina-026", {"employee_rfc": ["rfc_check_digit"]}, "withheld"),
        (
            "nomina-030",
            {
                "total_earnings": ["reference_mismatch"],
                "net_pay": ["reference_mismatch"],
                "earning_lines": ["reference_mismatch"],
            },
            "withheld",
        ),
    ],
)
def test_each_sample_shows_what_its_label_says(
    sample_id: str, reasons: dict[str | None, list[str]], capacity: str, app: FastAPI
) -> None:
    result = analysis_of(sample_id, app)

    assert reasons_of(result) == reasons
    assert result["status"] == ("needs_review" if reasons else "accepted")
    assert result["capacity"]["status"] == capacity
    assert ("amount_cents" in result["capacity"]) == (capacity == "calculated")


def test_the_clean_sample_has_the_evidence_of_each_field_and_its_capacity(app: FastAPI) -> None:
    result = analysis_of("nomina-004", app)

    printed = [
        field
        for field in result["fields"]
        if "read" in field and field["decision"]["status"] != "absent"
    ]
    assert len(printed) == 10
    for field in printed:
        assert field["decision"] == {"status": "accepted", "reasons": []}
        assert field["read"]["value"] in field["read"]["evidence"]
    # 40% of 15,283.59, which is the net pay with the loan added, minus the loan.
    assert result["capacity"] == {
        "status": "calculated",
        "amount_cents": 477_199,
        "loans_cents": 134_145,
        "cap_basis_points": 4_000,
    }


def test_the_altered_sample_shows_the_value_as_the_model_read_it(app: FastAPI) -> None:
    net_pay = field_of(analysis_of("nomina-025", app), "net_pay")

    assert net_pay["read"]["value"] == "18,388.10"
    assert net_pay["decision"]["reasons"] == [
        {
            "code": "net_pay_mismatch",
            "message": (
                "Percepciones más otros pagos menos deducciones no es igual al neto a pagar."
            ),
        }
    ]


def test_a_sample_that_cannot_be_read_says_that_the_model_was_not_called(
    data_dir: Path, tmp_path: Path
) -> None:
    damaged = shutil.copytree(data_dir, tmp_path / "damaged")
    (damaged / "corpus" / "nomina-004.pdf").write_bytes(b"not a PDF")

    result = analysis_of("nomina-004", create_app(demo_service(damaged), Mode.PUBLIC))

    assert result["origin"] == {"code": "not_called", "label": "No se consultó al modelo"}
    assert (result["model"], reasons_of(result)[None]) == (None, ["unreadable_document"])


@pytest.mark.parametrize("sample_id", [RFC, "nomina-002", "NOMINA-004", "nomina-004.pdf"])
def test_an_id_that_is_not_listed_is_refused_and_not_repeated(
    sample_id: str, app: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = send(app, "POST", f"/api/samples/{sample_id}/analysis")

    assert response.status_code == 404
    assert response.json() == {
        "code": "unknown_item",
        "message": "El elemento solicitado no está en la lista de la demo.",
    }
    assert sample_id not in logs.text


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/questions/answer"),
        ("POST", "/api/questions/answer"),
        ("GET", "/api/samples/nomina-004/analysis"),
        ("POST", "/api/samples/nomina-004/analysis/"),  # a redirect would repeat the URL
    ],
)
def test_a_question_in_the_url_is_refused_and_not_logged(
    method: str, path: str, app: FastAPI, logs: pytest.LogCaptureFixture
) -> None:
    response = send(app, method, path, params={"question": f"plazo para {RFC}"})

    assert 400 <= response.status_code < 500
    assert set(response.json()) == {"code", "message"}
    shown = f"{response.text} {response.headers} {logs.text}"
    assert f"{method} " in logs.text  # the request has its line
    assert RFC not in shown
    assert "plazo" not in shown


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_the_pages_that_the_framework_adds_are_not_served(path: str, app: FastAPI) -> None:
    assert send(app, "GET", path).status_code == 404
