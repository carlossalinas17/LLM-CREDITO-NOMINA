"""BM25 over the clauses: what counts as the same word, and the order it gives."""

import unicodedata

import pytest

from app.core.policy_document import Passage
from app.core.words import folded
from app.infrastructure.bm25_retriever import Bm25Retriever, term_keys

LIMIT = 5

# After the articles are dropped, 3, 5 and 4 words with the heading: 4 on average.
TERM = Passage(1, "Plazo", "El plazo fijo.")
AMOUNT = Passage(2, "Monto", "Monto fijo del plazo mayor.")
RATE = Passage(3, "Tasa", "La tasa es fija y anual.")


def numbers(retriever: Bm25Retriever, question: str) -> list[int]:
    return [passage.number for passage in retriever.retrieve(question)]


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("autorizacion", "autorización"),
        ("PRÉSTAMO", "préstamos"),
        ("autorizacion", "autorizaciones"),
        ("interés", "intereses"),
    ],
)
def test_case_accents_and_number_do_not_make_another_term(one: str, other: str) -> None:
    assert term_keys(one) & term_keys(other)
    assert not term_keys(one) & term_keys("nómina")


def test_an_inflected_word_finds_its_only_clause() -> None:
    loans = Passage(2, "Descuentos", "Los préstamos se restan.")

    retriever = Bm25Retriever((TERM, loans, RATE), LIMIT)

    assert retriever.retrieve("PRÉSTAMO") == (loans,)


def test_equal_relevance_is_ordered_by_clause_number() -> None:
    later, earlier = Passage(9, "Aval", "Sin aval."), Passage(4, "Aval", "Sin aval.")
    retriever = Bm25Retriever((later, TERM, earlier), LIMIT)

    assert numbers(retriever, "¿Se pide aval?") == [4, 9]
    assert numbers(retriever, "¿Se pide aval?") == [4, 9]


@pytest.mark.parametrize("question", ["¿Cuál es el de la?", "¿Y para quién?", "", "¿?"])
def test_a_question_of_words_without_meaning_finds_nothing(question: str) -> None:
    clause = Passage(1, "Para quién es", "Es para la persona de la nómina, y no para el patrón.")

    assert Bm25Retriever((clause, TERM), LIMIT).retrieve(question) == ()


def test_the_scores_are_the_ones_computed_by_hand() -> None:
    """`plazo` is in 2 of 3 clauses: idf = ln(1 + 1.5 / 2.5) = 0.470004.

    Clause 1 has it twice in 3 words: 2 * 2.2 / (2 + 1.2 * (0.25 + 0.75 * 3 / 4)) = 1.478992.
    Clause 2 has it once in 5 words: 2.2 / (1 + 1.2 * (0.25 + 0.75 * 5 / 4)) = 0.907216.
    """
    ranking = Bm25Retriever((RATE, AMOUNT, TERM), LIMIT).ranking("¿Cuál es el plazo?")

    assert [passage for passage, _ in ranking] == [TERM, AMOUNT]
    assert [score for _, score in ranking] == pytest.approx([0.695131, 0.426395], abs=1e-6)


def test_only_the_best_passages_up_to_the_limit_are_returned() -> None:
    clauses = [Passage(number, "Plazo", "Plazo " * number) for number in range(1, 8)]

    assert numbers(Bm25Retriever(clauses, LIMIT), "plazo") == [7, 6, 5, 4, 3]


@pytest.mark.parametrize("word", ["renovación", "órdenes", "mes", "crédito", "interés", "país"])
def test_a_plural_or_a_missing_accent_never_depends_on_the_stemmer(word: str) -> None:
    keys = term_keys(word)

    for written in (word.upper(), folded(word), f"{folded(word)}s", f"{folded(word)}es"):
        assert keys & term_keys(written), written


def test_a_singular_of_two_letters_is_not_a_term() -> None:
    assert not term_keys("mes") & term_keys("me")


def test_a_word_that_is_only_in_a_heading_matches() -> None:
    renewal = Passage(4, "Renovación", "Se pide al pagar la mitad.")

    assert numbers(Bm25Retriever((TERM, renewal), LIMIT), "¿Cuándo hay renovaciones?") == [4]


@pytest.mark.parametrize(
    "question", ["¿QUÉ ESTÁ?", "Según ÉL", unicodedata.normalize("NFD", "qué")]
)
def test_an_accented_or_capitalized_word_without_meaning_is_dropped(question: str) -> None:
    clause = Passage(1, "Que esta", "Según él, que está.")

    assert Bm25Retriever((clause, TERM), LIMIT).retrieve(question) == ()


def test_accents_written_as_separate_characters_are_the_same_word() -> None:
    clause = Passage(4, "Nómina", "La nómina.")
    question = unicodedata.normalize("NFD", "¿nómina?")

    assert question != "¿nómina?"
    assert numbers(Bm25Retriever((TERM, clause), LIMIT), question) == [4]


def test_a_term_of_every_clause_still_scores() -> None:
    """idf = ln(1 + 0.5 / 3.5) = 0.133531, times the length factor of 3, 4 and 5 words."""
    ranking = Bm25Retriever((TERM, AMOUNT, RATE), LIMIT).ranking("fijo")

    assert [passage for passage, _ in ranking] == [TERM, RATE, AMOUNT]
    assert [score for _, score in ranking] == pytest.approx(
        [0.148744, 0.133531, 0.121142], abs=1e-6
    )


def test_the_words_of_a_question_add_up_and_each_one_counts_once() -> None:
    retriever = Bm25Retriever((TERM, AMOUNT, RATE), LIMIT)

    once = retriever.ranking("plazo fijo")

    # 0.695131 + 0.148744 for clause 1, and 0.426395 + 0.121142 for clause 2.
    assert [passage for passage, _ in once] == [TERM, AMOUNT, RATE]
    assert [score for _, score in once] == pytest.approx([0.843875, 0.547537, 0.133531], abs=1e-6)
    assert retriever.ranking("plazo fijo, PLAZO") == once


@pytest.mark.parametrize("clauses", [(), (Passage(1, "Que es", "Es lo que es."),)])
def test_a_document_without_words_to_find_gives_nothing(clauses: tuple[Passage, ...]) -> None:
    assert Bm25Retriever(clauses, LIMIT).retrieve("¿Cuál es el plazo?") == ()


def test_the_written_form_joins_a_verb_that_its_unaccented_form_does_not() -> None:
    assert term_keys("pagaría") & term_keys("pagar")
    assert not term_keys("pagaria") & term_keys("pagar")


def test_a_difference_in_the_last_bits_of_a_score_is_a_tie() -> None:
    """Both clauses have the same counts in another order, and floats do not add up alike."""
    earlier = Passage(4, "Aval", "Plazo, monto, monto, monto, tasa.")
    later = Passage(9, "Aval", "Plazo, monto, tasa, tasa, tasa.")

    ranking = Bm25Retriever((earlier, later), LIMIT).ranking("plazo, monto y tasa")

    assert [(passage.number, score) for passage, score in ranking] == [
        (4, 0.651148417),
        (9, 0.651148417),
    ]
