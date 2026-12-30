"""RFC and CURP checks. Every identifier is synthetic and has an impossible birth date.

The RFC check digits were computed by hand from the character table cited in
`app/core/identifiers.py`, never with the code under test. Worked example,
ZUQX850230AB, with weights 13 down to 2:

    Z 36*13 + U 31*12 + Q 27*11 + X 34*10 + 8*9 + 5*8 + 0*7 + 2*6 + 3*5 + 0*4
    + A 10*3 + B 11*2 = 1668 = 11*151 + 7, and 11 - 7 = 4
"""

import pytest

from app.core.identifiers import IdentifierProblem, curp_problem, rfc_check_digit, rfc_problem

HAND_COMPUTED = [
    ("ZUQX850230AB", "4"),  # sum 1668, remainder 7
    ("ZUQX8502301A", "0"),  # sum 1639, remainder 0
    ("ZUQX85023001", "A"),  # sum 1618, remainder 1
    ("ZUQX850431AB", "A"),  # sum 1684, remainder 1; April 31
    ("ÑUQX850230AB", "0"),  # sum 1694, remainder 0
    ("Z&QX850230AB", "0"),  # sum 1584, remainder 0
    ("ZQX850230AB", "8"),  # company: a leading blank adds 37*13; sum 1741, remainder 3
]


@pytest.mark.parametrize(("body", "digit"), HAND_COMPUTED)
def test_check_digit_matches_the_hand_computation(body: str, digit: str) -> None:
    assert rfc_check_digit(body) == digit


@pytest.mark.parametrize(("body", "digit"), HAND_COMPUTED)
def test_rfc_with_an_impossible_date_passes(body: str, digit: str) -> None:
    assert rfc_problem(body + digit) is None


@pytest.mark.parametrize(
    "rfc",
    [
        "ZUQX850230AB5",
        "ZUQX8502301AA",  # the correct digit is 0
        "ZUQX850230010",  # the correct digit is A
        "UZQX850230AB4",  # first two letters swapped
        "ZQX850230AB4",
    ],
)
def test_wrong_check_digit_is_reported(rfc: str) -> None:
    assert rfc_problem(rfc) is IdentifierProblem.RFC_CHECK_DIGIT


@pytest.mark.parametrize(
    "rfc",
    [
        "",
        "ZUQX851330AB4",  # month 13
        "ZUQX850030AB4",  # month 00
        "ZUQX850232AB4",  # day 32
        "ZUQX850200AB4",  # day 00
        "ZUQX850230ABB",  # the last character is a digit or A
        "ZUQX850230",
        "ZQ850230AB4",
        "ZUQXX850230AB4",
        "ZUQX-850230-AB4",
        "zuqx850230ab4",
        "ZUQX850230AB4\n",
        "ZUQX85023\u0660AB4",  # digit of another script
    ],
)
def test_rfc_outside_the_sat_pattern_is_reported(rfc: str) -> None:
    assert rfc_problem(rfc) is IdentifierProblem.RFC_FORMAT


@pytest.mark.parametrize(
    "curp",
    [
        "ZUQX850230HDFRRL07",
        "ZUQX850230HDFRRL08",  # format only: the last digit is not verified
        "ZUQX850431MNERRLA7",  # April 31, letter in the homonym position
        "ZUQX850230XDFRRL07",  # the SAT pattern also accepts X as the sex
    ],
)
def test_curp_with_an_impossible_date_passes(curp: str) -> None:
    assert curp_problem(curp) is None


@pytest.mark.parametrize(
    "curp",
    [
        "",
        "ZUQX851330HDFRRL07",  # month 13
        "ZUQX850232HDFRRL07",  # day 32
        "ZQUX850230HDFRRL07",  # the second letter is a vowel or X
        "ZUQX850230BDFRRL07",  # sex
        "ZUQX850230HZZRRL07",  # state
        "ZUQX850230HDFARL07",  # vowel among the internal consonants
        "ZUQX850230HDFRRL0A",  # the last character is a digit
        "ZUQX850230HDFRRL0",
        "ZUQX850230HDFRRL077",
        "zuqx850230hdfrrl07",
        "ZUQX850230HDFRRL07\n",
    ],
)
def test_curp_outside_the_sat_pattern_is_reported(curp: str) -> None:
    assert curp_problem(curp) is IdentifierProblem.CURP_FORMAT
