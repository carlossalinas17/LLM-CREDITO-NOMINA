"""The page as it is served: what each mode offers, and what it cannot do with a value."""

import re
from html.parser import HTMLParser
from pathlib import Path
from typing import get_args

import pytest
from fastapi import FastAPI

from app.api.app import create_app
from app.api.schemas import CalculatedCapacity, DecisionResult, PolicyResult, WithheldCapacity
from app.api.service import demo_service
from app.core.review import ReviewStatus
from app.core.validation import default_rules
from app.settings import MAX_PDF_BYTES, MAX_PDF_PAGES, Mode
from tests.web import send

LOCAL_MODES = [Mode.LOCAL_REPLAY, Mode.LOCAL_LIVE]
POLICY = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"


class Page(HTMLParser):
    """The elements of a page with their attributes, and its text."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.elements: list[tuple[str, dict[str, str]]] = []
        self.comments: list[str] = []
        self._text: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append((tag, {name: value or "" for name, value in attrs}))

    def handle_data(self, data: str) -> None:
        self._text.append(data)

    def handle_comment(self, data: str) -> None:
        self.comments.append(data)

    @property
    def text(self) -> str:
        return " ".join("".join(self._text).split())

    @property
    def tags(self) -> list[str]:
        return [tag for tag, _ in self.elements]

    def by_id(self, id_: str) -> tuple[str, dict[str, str]]:
        (found,) = [element for element in self.elements if element[1].get("id") == id_]
        return found


def page_of(app: FastAPI) -> Page:
    response = send(app, "GET", "/")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    return Page(response.text)


def app_in(mode: Mode, data_dir: Path) -> FastAPI:
    return create_app(demo_service(data_dir), mode)


@pytest.fixture
def public(data_dir: Path) -> FastAPI:
    return app_in(Mode.PUBLIC, data_dir)


# What it says.


@pytest.mark.parametrize("mode", Mode)
def test_the_page_has_its_notices_in_every_mode(mode: Mode, data_dir: Path) -> None:
    text = page_of(app_in(mode, data_dir)).text

    assert "Todos los datos son sintéticos" in text
    assert "La política de crédito es ficticia" in text
    assert "La capacidad de descuento es un cálculo: no aprueba un crédito" in text
    assert (
        "Las reglas se ejecutan en cada solicitud, aunque la respuesta del modelo esté grabada."
        in text
    )


def test_the_page_has_its_three_stages_and_its_two_columns(public: FastAPI) -> None:
    page = page_of(public)

    assert page.elements[0] == ("html", {"lang": "es-MX"})
    (body,) = [attributes for tag, attributes in page.elements if tag == "body"]
    assert body == {"data-etapa": "elegir"}
    classes = [attributes.get("class", "") for _, attributes in page.elements]
    assert [name for name in classes if name.startswith("etapa ")] == [
        "etapa etapa--elegir",
        "etapa etapa--progreso",
        "etapa etapa--resultado",
    ]
    for heading in ("Elige un recibo de nómina", "Consulta la política de crédito"):
        assert heading in page.text
    assert "El modelo lee y las reglas deciden." in page.text
    assert page.text.index("Lo que leyó el modelo") < page.text.index(
        "Lo que decidieron las reglas"
    )


def test_the_notices_are_outside_of_every_stage(public: FastAPI) -> None:
    """A stage is hidden while another one is shown."""
    html = send(public, "GET", "/").text

    assert html.count("<section") == html.count("</section>")
    assert html.index("Todos los datos son sintéticos") > html.rindex("</section>")


def test_the_public_page_has_no_control_to_send_anything(public: FastAPI) -> None:
    page = page_of(public)
    catalog = send(public, "GET", "/api/catalog").json()

    assert (len(catalog["samples"]), len(catalog["questions"])) == (6, 20)
    assert not {"input", "textarea", "form"} & set(page.tags)
    assert "archivo" not in page.text
    assert "local" not in " ".join(page.comments)  # their places are not left behind
    limits = f"(hasta {MAX_PDF_BYTES // 1024**2} MB y {MAX_PDF_PAGES} páginas)"
    assert f"Subir un PDF propio solo está disponible en modo local {limits}." in page.text


@pytest.mark.parametrize("mode", LOCAL_MODES)
def test_a_local_page_accepts_a_synthetic_receipt_and_a_question(
    mode: Mode, data_dir: Path
) -> None:
    app = app_in(mode, data_dir)
    page = page_of(app)

    assert [page.by_id(id_)[1]["type"] for id_ in ("pdf", "xml")] == ["file", "file"]
    assert page.by_id("free-text")[0] == "textarea"
    # The heading does not invite to send the receipt that the notice forbids.
    assert "Sube un recibo sintético Usa solo recibos sintéticos." in page.text
    html = send(app, "GET", "/").text
    places = [html.index(mark) for mark in ("etapa--elegir", 'id="pdf"', "etapa--progreso")]
    places += [html.index(mark) for mark in ('id="questions"', 'id="free-text"', 'id="answer"')]
    assert places == sorted(places)


@pytest.mark.parametrize("mode", Mode)
def test_every_control_has_a_label(mode: Mode, data_dir: Path) -> None:
    page = page_of(app_in(mode, data_dir))

    controls = [
        attributes["id"] for tag, attributes in page.elements if tag in ("input", "textarea")
    ]
    labelled = [attributes["for"] for tag, attributes in page.elements if tag == "label"]
    assert controls == labelled
    assert len(controls) == (0 if mode is Mode.PUBLIC else 3)


@pytest.mark.parametrize("mode", Mode)
def test_the_progress_and_the_errors_are_announced(mode: Mode, data_dir: Path) -> None:
    page = page_of(app_in(mode, data_dir))

    table = {"table", "rowgroup", "row", "columnheader"}  # written for the narrow layout
    roles = [attributes["role"] for _, attributes in page.elements if "role" in attributes]
    assert sorted(set(roles) & table) == sorted(table)
    assert sorted(role for role in roles if role not in table) == [
        "alert",
        "alert",
        "group",
        "progressbar",
        "status",
    ]
    (message,) = [
        attributes
        for _, attributes in page.elements
        if attributes.get("class") == "progreso__mensaje"
    ]
    assert message["aria-live"] == "polite"


def test_the_progress_names_the_real_number_of_rules(public: FastAPI) -> None:
    script = send(public, "GET", "/static/app.js").text

    # Without an XML there is nothing to compare, so the last one does not apply.
    assert "Hasta ocho comprobaciones sobre lo que se leyó." in script
    assert len(default_rules()) == 8


@pytest.mark.parametrize("mode", LOCAL_MODES)
def test_the_page_has_the_messages_of_the_server_for_a_file_that_is_too_large(
    mode: Mode, data_dir: Path
) -> None:
    """The script shows them before it sends the file."""
    page = page_of(app_in(mode, data_dir))

    assert page.by_id("pdf")[1]["data-too-large"] == "El PDF supera el límite de 5 MB."
    assert page.by_id("xml")[1]["data-too-large"] == "El XML supera el límite de 1 MB."


def test_the_page_has_a_text_for_every_code_that_comes_without_a_label(public: FastAPI) -> None:
    copy = page_of(public).by_id("page")[1]

    codes = [f"{kind}_{status}" for kind in ("status", "next") for status in ReviewStatus]
    codes += [f"decision_{code}" for code in _codes(DecisionResult, "status")]
    codes += [f"outcome_{code}" for code in _codes(PolicyResult, "outcome")]
    codes += [
        f"capacity_{code}"
        for schema in (CalculatedCapacity, WithheldCapacity)
        for code in _codes(schema, "status")
    ]
    assert len(codes) == 12
    assert [code for code in codes if not copy.get(f"data-{code}")] == []
    assert copy["data-capacity_withheld"] == "Capacidad no calculada"


def _codes(schema: type, field: str) -> tuple[str, ...]:
    return get_args(schema.__annotations__[field])


# What it cannot do.


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/", 200),
        ("GET", "/static/app.js", 200),
        ("GET", "/static/app.css", 200),
        ("GET", "/api/catalog", 200),
        ("POST", "/api/samples/nomina-004/analysis", 200),
        ("POST", "/api/samples/nomina-002/analysis", 404),
        ("POST", "/api/questions/answer", 403),
        ("GET", "/unknown", 404),
        ("DELETE", "/", 405),
    ],
)
def test_every_response_has_the_content_policy(
    method: str, path: str, status: int, public: FastAPI
) -> None:
    response = send(public, method, path)

    assert response.status_code == status
    assert response.headers.get_list("content-security-policy") == [POLICY]


def test_an_unexpected_error_has_the_content_policy_too(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FaultyExtractor:
        def extract(self, document: object) -> None:
            raise ValueError

    monkeypatch.setattr("app.api.service.replay_extractor", lambda *_: FaultyExtractor())

    response = send(app_in(Mode.PUBLIC, data_dir), "POST", "/api/samples/nomina-004/analysis")

    assert response.status_code == 500
    assert response.headers.get_list("content-security-policy") == [POLICY]


@pytest.mark.parametrize("mode", Mode)
def test_the_page_has_nothing_inline_and_nothing_of_another_site(
    mode: Mode, data_dir: Path
) -> None:
    app = app_in(mode, data_dir)
    page = page_of(app)

    loaded = [
        (tag, attributes[name])
        for tag, attributes in page.elements
        for name in ("src", "href")
        if name in attributes
    ]
    assert loaded == [("link", "/static/app.css"), ("script", "/static/app.js")]
    assert "style" not in page.tags
    names = {name for _, attributes in page.elements for name in attributes}
    assert "style" not in names
    assert [name for name in names if name.startswith("on")] == []
    for path in ("/", "/static/app.js", "/static/app.css"):
        assert re.findall(r"https?:|@import|url\(", send(app, "GET", path).text) == []


@pytest.mark.parametrize("mode", LOCAL_MODES)
def test_a_browser_without_the_script_cannot_put_a_question_in_the_url(
    mode: Mode, data_dir: Path
) -> None:
    """It would send a form with GET, and only the controls that have a name."""
    page = page_of(app_in(mode, data_dir))

    assert "textarea" in page.tags
    assert "form" not in page.tags
    names = [attributes["name"] for _, attributes in page.elements if "name" in attributes]
    assert names == ["viewport"]
    buttons = [attributes["type"] for tag, attributes in page.elements if tag == "button"]
    assert buttons == ["button"] * 4  # upload, go back, ask and load again


@pytest.mark.parametrize(
    ("name", "media_type"),
    [
        ("app.js", "text/javascript; charset=utf-8"),
        # A browser does not apply a stylesheet of another type.
        ("app.css", "text/css; charset=utf-8"),
    ],
)
def test_the_files_of_the_page_have_their_type(name: str, media_type: str, public: FastAPI) -> None:
    response = send(public, "GET", f"/static/{name}")

    assert response.status_code == 200
    assert response.headers["content-type"] == media_type
    assert len(response.content) > 500


@pytest.mark.parametrize("name", ["app.js", "app.css"])
@pytest.mark.parametrize("asked", ["foo=1", "ZUQX", "bytes=99999999-", "bytes=0-9"])
def test_a_range_is_ignored(asked: str, name: str, public: FastAPI) -> None:
    """A refused one would be an error with no code and no message in Spanish."""
    whole = send(public, "GET", f"/static/{name}")

    response = send(public, "GET", f"/static/{name}", headers={"Range": asked})

    assert (response.status_code, response.content) == (200, whole.content)
    assert response.headers["content-type"] == whole.headers["content-type"]


@pytest.mark.parametrize(
    "path",
    [
        "local-controls.html",
        "local-question.html",
        "index.html",
        "../app.py",
        "%2e%2e%2fapp.py",
        "",
        "app",
    ],
)
def test_no_other_file_is_served(path: str, public: FastAPI) -> None:
    response = send(public, "GET", f"/static/{path}")

    assert (response.status_code, response.json()["code"]) == (404, "not_found")


def test_the_outline_of_the_focus_can_be_seen_on_every_background(public: FastAPI) -> None:
    """WCAG 2.2 asks for a contrast of 3:1 in what is not text."""
    styles = send(public, "GET", "/static/app.css").text
    colors = _palette(styles)

    # The color of the focus is light, so there is a dark ring between it and a light ground.
    assert re.findall(r"outline: ([^;]+);", styles) == ["3px solid var(--color-foco)"]
    assert "box-shadow: 0 0 0 2px var(--color-marca);" in styles
    for ground in ("fondo", "superficie", "seleccion", "foco"):
        assert _contrast(colors["marca"], colors[ground]) >= 3


@pytest.mark.parametrize(
    ("text", "ground"),
    [
        *((text, "fondo") for text in ("tinta", "tinta-suave", "tinta-tenue", "revision")),
        *((text, "superficie") for text in ("tinta", "tinta-suave", "tinta-tenue", "marca")),
        ("tinta", "seleccion"),
        ("neutro", "paso"),
        ("neutro", "neutro-fondo"),
        ("superficie", "ok"),
        *((text, "ok-fondo") for text in ("ok", "tinta", "tinta-tenue")),
        *((text, "revision-fondo") for text in ("revision", "revision-titulo", "tinta")),
        *((text, "marca") for text in ("marca-texto", "marca-tenue")),
    ],
)
def test_the_text_can_be_read_on_its_background(text: str, ground: str, public: FastAPI) -> None:
    """WCAG 2.2 AA asks for a contrast of 4.5:1 in text."""
    colors = _palette(send(public, "GET", "/static/app.css").text)

    assert _contrast(colors[text], colors[ground]) >= 4.5


def _palette(styles: str) -> dict[str, str]:
    """Every color of the page. They are defined once, so none is written in a rule."""
    colors = dict(re.findall(r"--color-([\w-]+): (#\w+);", styles))
    assert len(colors) == len(re.findall(r"#[0-9a-fA-F]{3,6}\b", styles))
    return colors


def _contrast(one: str, other: str) -> float:
    darker, lighter = sorted((_luminance(one), _luminance(other)))
    return (lighter + 0.05) / (darker + 0.05)


def _luminance(color: str) -> float:
    red, green, blue = (_linear(value / 255) for value in bytes.fromhex(color.removeprefix("#")))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _linear(channel: float) -> float:
    return channel / 12.92 if channel <= 0.04045 else float(((channel + 0.055) / 1.055) ** 2.4)


def test_the_script_only_writes_text(public: FastAPI) -> None:
    script = send(public, "GET", "/static/app.js").text

    sinks = r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function|srcdoc"
    assert re.findall(sinks, script) == []
    assert "textContent" in script
    assert '"X-Requested-With": "nomina-demo"' in script
    assert script.count("fetch(") == 1  # every request goes through the one that sets the header


def test_a_narrow_table_shows_the_state_under_its_field(public: FastAPI) -> None:
    styles = send(public, "GET", "/static/app.css").text.replace("\r\n", "\n")  # Git on Windows
    page = send(public, "GET", "/").text
    script = send(public, "GET", "/static/app.js").text

    # The rows are stacked by the width of the table, not of the window.
    assert re.search(r"\.desborde \{[^}]*container-type: inline-size", styles)
    (narrow,) = re.findall(r"@container \(max-width: \d+px\) \{\n(.*?)\n\}\n", styles, re.DOTALL)
    assert "min-width: 0" in narrow
    assert re.search(r"td:last-child \{[^}]*grid-column: 1", narrow)
    # A table that is not laid out as one keeps its roles.
    assert '<table class="campos" role="table">' in page
    for role in ("row", "rowheader", "cell"):
        assert f'"{role}"' in script
