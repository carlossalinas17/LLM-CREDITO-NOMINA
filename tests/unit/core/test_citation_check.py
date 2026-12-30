"""The ordered checks: what the analyst may see of an answer the model wrote."""

import unicodedata

import pytest

from app.core.citation_check import citation_problem, review_draft
from app.core.policy_answer import (
    AnswerDraft,
    Answered,
    AnswerWithheld,
    Citation,
    DraftCitation,
    NotInPolicy,
    NotInPolicyCause,
    WithheldAnswerReason,
)
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, RejectionCode
from app.core.receipt import ExtractionMeta

META = ExtractionMeta("fake-model", "policy-answer-test", 900, 60, 1_200)
CAP = Passage(8, "Tope", "El tope de descuento es 40% del neto a pagar más los préstamos vigentes.")
TERM = Passage(16, "Plazo", "El plazo mínimo del crédito es de 6 meses y el máximo es de 36 meses.")
SENT = (CAP, TERM)

CAP_QUOTE = DraftCitation("8", "El tope de descuento es 40% del neto")
TERM_QUOTE = DraftCitation("16", "el máximo es de 36 meses")


def draft(answer: str | None, *citations: DraftCitation) -> AnswerDraft:
    return AnswerDraft(answer, citations, META)


def test_a_verified_answer_is_shown_with_its_clause_and_its_quote() -> None:
    outcome = review_draft(draft("El tope es de 40%.", CAP_QUOTE), SENT)

    assert outcome == Answered("El tope es de 40%.", (Citation(CAP, CAP_QUOTE.quote),))


def test_a_null_answer_is_not_in_the_policy() -> None:
    assert review_draft(draft(None), SENT) == NotInPolicy(NotInPolicyCause.NO_ANSWER_FOUND)


@pytest.mark.parametrize("code", RejectionCode)
def test_a_rejected_response_is_withheld_as_invalid(code: RejectionCode) -> None:
    outcome = review_draft(AnswerRejected(code, META), SENT)

    assert outcome == AnswerWithheld(WithheldAnswerReason.INVALID_RESPONSE)


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        pytest.param(
            draft(" \n", CAP_QUOTE), WithheldAnswerReason.INVALID_RESPONSE, id="blank answer"
        ),
        pytest.param(
            draft("El tope es de 40%."), WithheldAnswerReason.NO_CITATION, id="without evidence"
        ),
        pytest.param(
            draft("El tope es de 40%.", CAP_QUOTE, DraftCitation("9", CAP_QUOTE.quote)),
            WithheldAnswerReason.UNKNOWN_PASSAGE,
            id="one passage of two was not sent",
        ),
        pytest.param(
            draft("El plazo máximo es de 36 meses.", DraftCitation("8", TERM_QUOTE.quote)),
            WithheldAnswerReason.QUOTE_NOT_FOUND,
            id="quote from another passage",
        ),
        pytest.param(
            draft("El descuento es de 4,800.00 pesos.", CAP_QUOTE, TERM_QUOTE),
            WithheldAnswerReason.UNSUPPORTED_NUMBER,
            id="computed figure",
        ),
    ],
)
def test_the_check_that_fails_is_the_reason_to_withhold(
    result: AnswerDraft, reason: WithheldAnswerReason
) -> None:
    assert review_draft(result, SENT) == AnswerWithheld(reason)


def test_a_withheld_answer_is_not_presented_as_not_in_the_policy() -> None:
    withheld = review_draft(draft("Se aprueba el crédito.", DraftCitation("99", "x")), SENT)
    not_found = review_draft(draft(None), SENT)

    assert isinstance(withheld, AnswerWithheld)
    assert withheld.message == (
        "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento."
    )
    assert isinstance(not_found, NotInPolicy)
    assert not_found.message == "No se encontró la respuesta en la política."
    # The rejected answer is not in the result.
    assert "aprueba" not in repr(withheld)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        pytest.param(
            draft(None, DraftCitation("99", "x")),
            NotInPolicy(NotInPolicyCause.NO_ANSWER_FOUND),
            id="a null answer before its citations",
        ),
        pytest.param(
            draft("", DraftCitation("99", "x")),
            AnswerWithheld(WithheldAnswerReason.INVALID_RESPONSE),
            id="a blank answer before its citations",
        ),
        pytest.param(
            draft(
                "Son 99.", DraftCitation("8", "no está en la cláusula"), DraftCitation("99", "x")
            ),
            AnswerWithheld(WithheldAnswerReason.UNKNOWN_PASSAGE),
            id="every passage before any quote",
        ),
        pytest.param(
            draft("Son 99.", CAP_QUOTE, DraftCitation("16", "no está en la cláusula")),
            AnswerWithheld(WithheldAnswerReason.QUOTE_NOT_FOUND),
            id="every quote before any number",
        ),
    ],
)
def test_the_first_check_that_applies_decides(
    result: AnswerDraft, expected: NotInPolicy | AnswerWithheld
) -> None:
    assert review_draft(result, SENT) == expected


@pytest.mark.parametrize("passage_id", ["08", " 8", "8.", "cláusula 8", ""])
def test_a_passage_is_cited_by_its_exact_id(passage_id: str) -> None:
    citation = DraftCitation(passage_id, CAP_QUOTE.quote)

    assert citation_problem(citation, SENT) is WithheldAnswerReason.UNKNOWN_PASSAGE


@pytest.mark.parametrize("quote", ["", "40%", "es 40% del"])
def test_a_quote_of_fewer_than_four_words_is_too_short(quote: str) -> None:
    assert quote in CAP.text

    assert citation_problem(DraftCitation("8", quote), SENT) is WithheldAnswerReason.QUOTE_NOT_FOUND


def test_a_quote_of_four_words_is_long_enough() -> None:
    assert citation_problem(DraftCitation("8", "es 40% del neto"), SENT) is None


@pytest.mark.parametrize(
    "quote",
    [
        " El tope de\n descuento\tes 40% ",
        unicodedata.normalize("NFD", "más los préstamos vigentes"),
    ],
)
def test_the_unicode_form_and_the_whitespace_of_a_quote_are_ignored(quote: str) -> None:
    assert quote not in CAP.text

    assert citation_problem(DraftCitation("8", quote), SENT) is None


def test_the_form_of_the_clause_is_ignored_like_the_one_of_the_quote() -> None:
    wrapped = Passage(8, "Tope", unicodedata.normalize("NFD", "Más los préstamos\nvigentes."))

    assert citation_problem(DraftCitation("8", "Más los préstamos vigentes"), (wrapped,)) is None


@pytest.mark.parametrize(
    ("passage_id", "quote"),
    [
        ("8", "EL TOPE DE DESCUENTO ES 40%"),
        ("8", "mas los prestamos vigentes"),
        ("16", "el máximo es de 3"),  # printed as 36
        ("16", "6 meses y el máximo es de 36 meses y medio"),
    ],
)
def test_a_quote_that_differs_from_the_clause_is_not_found(passage_id: str, quote: str) -> None:
    citation = DraftCitation(passage_id, quote)

    assert citation_problem(citation, SENT) is WithheldAnswerReason.QUOTE_NOT_FOUND


def test_the_heading_of_a_clause_cannot_be_quoted() -> None:
    clause = Passage(20, "Renovación de un crédito vigente", "Se permite un crédito por persona.")

    problem = citation_problem(DraftCitation("20", clause.heading), (clause,))

    assert problem is WithheldAnswerReason.QUOTE_NOT_FOUND


@pytest.mark.parametrize(
    ("answer", "is_supported"),
    [
        ("De 6 a 36 meses, con un tope de 140%.", True),  # each number in a different quote
        ("El tope es de 40%.", False),  # the quote prints 140%
        ("Son 6 meses, 36 meses y 12 meses.", False),  # only the last one is missing
        ("Son 3 meses.", False),
        ("Son 36.0 meses.", False),  # numbers are compared as printed
    ],
)
def test_every_number_of_the_answer_is_whole_in_some_quote(answer: str, is_supported: bool) -> None:
    clause = Passage(21, "Otro tope", "Este otro tope es de 140% del neto.")
    citations = (
        DraftCitation("21", "otro tope es de 140%"),
        DraftCitation("16", "6 meses y el máximo es de 36 meses"),
    )

    outcome = review_draft(draft(answer, *citations), (clause, TERM))

    if is_supported:
        assert outcome == Answered(
            answer, (Citation(clause, citations[0].quote), Citation(TERM, citations[1].quote))
        )
    else:
        assert outcome == AnswerWithheld(WithheldAnswerReason.UNSUPPORTED_NUMBER)


def test_a_number_that_only_the_clause_prints_is_not_supported() -> None:
    outcome = review_draft(draft("El mínimo es de 6 meses.", TERM_QUOTE), SENT)

    assert "6 meses" in TERM.text
    assert outcome == AnswerWithheld(WithheldAnswerReason.UNSUPPORTED_NUMBER)


@pytest.mark.parametrize(
    "answer",
    [
        "La tasa de interés es fija.",  # a real quote about another topic
        "El plazo máximo es de cuarenta meses.",  # a wrong number, written in words
    ],
)
def test_what_the_checks_cannot_see_is_answered(answer: str) -> None:
    """Known limits: only the evaluation can count these answers as wrong."""
    outcome = review_draft(draft(answer, TERM_QUOTE), SENT)

    assert outcome == Answered(answer, (Citation(TERM, TERM_QUOTE.quote),))
