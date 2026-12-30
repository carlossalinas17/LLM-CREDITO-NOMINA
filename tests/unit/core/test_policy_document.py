"""The credit policy as passages: one numbered clause each, complete or refused."""

import pytest

from app.core.policy_document import Passage, PolicyMalformed, parse_policy

THREE_CLAUSES = """\
# Política

Texto de presentación que no es una cláusula.

### 1. Tope

El tope es de 40%.

### 2. Periodo

Se usa el periodo del recibo.

Nunca se convierte a un mes.

### 10. Redondeo

Se redondea al centavo más cercano.
"""


def clause(number: int, text: str) -> str:
    return f"### {number}. Encabezado\n\n{text}\n"


def test_each_clause_is_one_passage_with_its_number_and_complete_text() -> None:
    assert parse_policy(THREE_CLAUSES) == (
        Passage(1, "Tope", "El tope es de 40%."),
        Passage(2, "Periodo", "Se usa el periodo del recibo. Nunca se convierte a un mes."),
        Passage(10, "Redondeo", "Se redondea al centavo más cercano."),
    )


def test_the_id_of_a_passage_is_its_clause_number() -> None:
    assert [passage.id for passage in parse_policy(THREE_CLAUSES)] == ["1", "2", "10"]


def test_a_repeated_clause_number_is_refused_by_its_number() -> None:
    document = clause(7, "Uno.") + clause(8, "Dos.") + clause(7, "Tres.")

    with pytest.raises(PolicyMalformed, match=r"clause 7\b"):
        parse_policy(document)


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_a_clause_without_text_is_refused_by_its_number(text: str) -> None:
    with pytest.raises(PolicyMalformed, match=r"clause 4\b"):
        parse_policy(clause(3, "Uno.") + clause(4, text))


def test_a_clause_over_the_word_limit_is_refused_by_its_number() -> None:
    with pytest.raises(PolicyMalformed, match=r"clause 5\b"):
        parse_policy(clause(5, "palabra " * 81))


def test_a_clause_at_the_word_limit_is_accepted() -> None:
    (passage,) = parse_policy(clause(5, "palabra\n" * 80))

    assert passage.text == " ".join(["palabra"] * 80)


@pytest.mark.parametrize(
    "document",
    [
        THREE_CLAUSES.replace("\n", "\r\n"),
        THREE_CLAUSES.replace("El tope es de", "El tope\nes  de "),
        THREE_CLAUSES.replace("más", "ma\u0301s"),
        THREE_CLAUSES.rstrip("\n"),
    ],
    ids=["line endings", "wrapped lines", "Unicode form", "no final newline"],
)
def test_the_layout_of_the_file_does_not_change_the_passages(document: str) -> None:
    assert document != THREE_CLAUSES
    assert parse_policy(document) == parse_policy(THREE_CLAUSES)


def test_a_document_without_numbered_clauses_has_no_passages() -> None:
    assert parse_policy("# Política\n\n### Sin número\n\nTexto.\n") == ()
