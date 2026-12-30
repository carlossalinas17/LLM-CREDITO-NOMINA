"""Fact matcher: whole numbers, percent signs and words, however they are printed."""

import pytest

from eval.policy_facts import states


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        ("El tope es de 40% del neto.", "40%"),
        ("El tope es de 40 % del neto.", "40%"),  # spacing
        ("Se aplica CADA  Quincena\ncompleta.", "cada quincena"),
        ("La antigüedad mínima", "ANTIGUEDAD MINIMA"),
        ("Son $12,800.00, por periodo.", "12,800.00"),
        ("Plazo: 36 quincenas.", "36 quincenas"),
    ],
)
def test_a_fact_is_stated_whatever_its_case_accents_and_spacing(text: str, fact: str) -> None:
    assert states(text, [fact])


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        ("El tope es de 140%.", "40%"),
        ("El tope es de 40.5%.", "40%"),
        ("Se resuelve en 40 días.", "40%"),
        ("El tope es de 40%.", "40 días"),
        ("Son 12,800.00 pesos.", "2,800.00"),
        ("Son 12,800.00 pesos.", "12,800"),
        ("La quincenal", "quincena"),  # part of a word
        ("36 meses o quincenas", "36 quincenas"),  # not contiguous
    ],
)
def test_a_fact_is_not_stated_by_part_of_a_number_or_by_other_words(text: str, fact: str) -> None:
    assert not states(text, [fact])


def test_any_variant_is_enough() -> None:
    text = "Se paga en seis meses."

    assert states(text, ["6 meses", "seis meses"])
    assert not states(text, ["6 meses", "medio año"])


@pytest.mark.parametrize("variant", ["", " \n", "-"])
def test_a_variant_without_tokens_states_nothing(variant: str) -> None:
    assert not states("El tope es de 40%.", [variant])
