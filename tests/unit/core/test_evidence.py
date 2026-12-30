"""Shared text comparison: what counts as printed, for receipts and for policy quotes."""

import pytest

from app.core.evidence import NUMBER, normalized_text, prints
from app.core.words import folded, folded_words


@pytest.mark.parametrize(
    "text",
    [
        "Crédito  de\n nómina",
        " Crédito de\tnómina\r\n",
        "Cre\u0301dito de no\u0301mina",  # the accents as separate characters
    ],
)
def test_unicode_form_and_whitespace_are_ignored(text: str) -> None:
    assert normalized_text(text) == "Crédito de nómina"


def test_case_and_accents_are_kept() -> None:
    assert normalized_text("CRÉDITO") == "CRÉDITO"
    assert normalized_text("credito") == "credito"


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("el tope es de 140%", "40%"),
        ("el tope es de 40.5%", "40"),
        ("un neto de 11,000.00 pesos", "1,000.00 pesos"),
    ],
)
def test_a_quote_that_cuts_a_number_is_not_printed(text: str, fragment: str) -> None:
    assert not prints(text, fragment)


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("el tope es de 40% del neto", "40%"),
        ("de 140% baja a 40%", "40%"),  # the first match is cut, the second is not
        ("un neto de 11,000.00 pesos", "un neto de 11,000.00"),
    ],
)
def test_a_quote_with_whole_numbers_is_printed(text: str, fragment: str) -> None:
    assert prints(text, fragment)


def test_printing_depends_on_case_and_accents() -> None:
    assert not prints("El tope", "el tope")
    assert not prints("crédito", "credito")


def test_a_number_is_taken_whole() -> None:
    text = "40% de 12,800.00 en 36 quincenas, código 009."

    assert NUMBER.findall(text) == ["40", "12,800.00", "36", "009"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("PRÉSTAMO", "prestamo"),
        ("Pre\u0301stamo", "prestamo"),
        ("Antigüedad del año: 40%\n", "antiguedad del ano: 40%\n"),  # nothing else changes
    ],
)
def test_folding_lowers_case_and_drops_accents(text: str, expected: str) -> None:
    assert folded(text) == expected


def test_folded_words_keep_their_uppercase_form() -> None:
    assert folded_words("Desc.Crédito núm. 3/12") == ["DESC", "CREDITO", "NUM", "3", "12"]


def test_folded_words_do_not_pass_through_the_lower_case() -> None:
    # Lowered first, the capital sharp s would come back as SS and join the two parts.
    assert folded_words("A\u1e9eB") == ["A", "B"]
