"""Money: exact parsing of printed amounts and a single, explicit rounding."""

import pytest

from app.core.money import Money


@pytest.mark.parametrize(
    ("printed", "cents"),
    [
        ("$10,000.00", 1_000_000),
        ("10,000.00", 1_000_000),
        ("10000.00", 1_000_000),
        ("1,234,567.89", 123_456_789),
        ("$950", 95_000),
        ("950.5", 95_050),
        ("950.05", 95_005),
        ("0.00", 0),
        # A float would lose the last cent of this amount.
        ("90,071,992,547,409.93", 9_007_199_254_740_993),
        # Decimal's default context would round this one: it keeps 28 digits.
        ("1234567890123456789012345678901.23", 123_456_789_012_345_678_901_234_567_890_123),
    ],
)
def test_printed_amount_converts_exactly(printed: str, cents: int) -> None:
    assert Money.from_text(printed) == Money(cents)


@pytest.mark.parametrize(
    "printed",
    [
        "10.000,00",  # ambiguous: point as the thousands separator
        "10,00",
        "1,0000.00",
        "1000,000.00",
        "10,000,00",
    ],
)
def test_ambiguous_separators_give_no_value(printed: str) -> None:
    assert Money.from_text(printed) is None


@pytest.mark.parametrize("printed", ["10.005", "10.000", "$1,234.5678"])
def test_more_than_two_decimals_give_no_value_instead_of_rounding(printed: str) -> None:
    assert Money.from_text(printed) is None


@pytest.mark.parametrize("printed", ["-10.00", "+10.00", "$-10.00", "-$10.00", "10.00-", "(10.00)"])
def test_signed_amounts_give_no_value(printed: str) -> None:
    assert Money.from_text(printed) is None


@pytest.mark.parametrize(
    "printed",
    [
        "",
        "$",
        "$$10.00",
        ".50",
        "10.",
        "1 000.00",
        "10.00\n",
        "1e3",
        "ten",
        "MXN 10.00",
        "\u0661\u0660.\u0660\u0660",
    ],
)
def test_text_outside_the_grammar_gives_no_value(printed: str) -> None:
    assert Money.from_text(printed) is None


@pytest.mark.parametrize(
    ("cents", "basis_points", "expected"),
    [
        (1_200_000, 4000, 480_000),
        (4_002, 4000, 1_601),  # 1600.8
        (1_001, 2500, 250),  # 250.25
        (1_003, 2500, 251),  # 250.75
        (-1_001, 2500, -250),
        (-1_003, 2500, -251),
        (0, 4000, 0),
    ],
)
def test_basis_points_round_to_the_nearest_cent(
    cents: int, basis_points: int, expected: int
) -> None:
    assert Money(cents).times_basis_points(basis_points) == Money(expected)


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (1_002, 251),  # 250.5: rounding half to even would give 250
        (1_006, 252),  # 251.5
        (2, 1),  # 0.5
        (-1_002, -251),  # -250.5: rounding half up would give -250
        (-2, -1),
        (100_000_000_000_000_002, 25_000_000_000_000_001),  # beyond float precision
    ],
)
def test_exact_half_cents_round_away_from_zero(cents: int, expected: int) -> None:
    assert Money(cents).times_basis_points(2500) == Money(expected)
