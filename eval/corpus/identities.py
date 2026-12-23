"""Synthetic identities that belong to nobody.

Given names are common ones. Surnames and employers are invented, and every RFC and CURP
carries a date that no calendar has, so none of them can have been issued. They still pass
the SAT patterns, and the RFC check digit is correct: only the date gives them away.
"""

import random
import re
from dataclasses import dataclass

from app.core.identifiers import rfc_check_digit

_IMPOSSIBLE_DAYS = ("0230", "0231", "0431", "0631", "0931", "1131")

_GIVEN_NAMES = (
    ("ANDREA", "M"),
    ("DANIEL", "H"),
    ("ELENA", "M"),
    ("GABRIEL", "H"),
    ("LUCÍA", "M"),
    ("MIGUEL", "H"),
    ("SOFÍA", "M"),
    ("TOMÁS", "H"),
)

_SURNAMES = (
    "XERVANDIL",
    "XIMBRALTO",
    "XOLBRENTI",
    "YASQUENDRI",
    "YOLTRAZU",
    "YURMENDAL",
    "ZALTOQUI",
    "ZEMPRUDO",
    "ZORLIMPA",
    "ZUVANDRI",
)

_EMPLOYERS = (
    ("ALIMENTOS", "TRUVEXIL"),
    ("LOGÍSTICA", "BRELMUNDI"),
    ("MANUFACTURAS", "ZYLTHERÁ"),
    ("SERVICIOS", "QUORVANTE"),
    ("TEXTILES", "OXVARENA"),
)

_CURP_STATES = ("DF", "JC", "NL", "PL", "YN")
_LETTERS_AND_DIGITS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789"

_INNER_VOWEL = re.compile(r"(?<=.)[AEIOU]")
_INNER_CONSONANT = re.compile(r"(?<=.)[B-DF-HJ-NP-TV-Z]")


@dataclass(frozen=True, slots=True)
class Employee:
    name: str
    rfc: str
    curp: str


@dataclass(frozen=True, slots=True)
class Employer:
    name: str
    rfc: str


def synthetic_employee(rng: random.Random) -> Employee:
    """Draw a person whose RFC and CURP share one impossible birth date."""
    given, sex = rng.choice(_GIVEN_NAMES)
    paternal, maternal = rng.sample(_SURNAMES, 2)
    shared = (
        f"{paternal[0]}{_first(_INNER_VOWEL, paternal)}{maternal[0]}{given[0]}"
        f"{_impossible_date(rng)}"
    )
    consonants = "".join(_first(_INNER_CONSONANT, name) for name in (paternal, maternal, given))
    ending = f"{rng.randrange(100):02d}"
    return Employee(
        name=f"{given} {paternal} {maternal}",
        rfc=_complete_rfc(shared, rng),
        curp=f"{shared}{sex}{rng.choice(_CURP_STATES)}{consonants}{ending}",
    )


def synthetic_employer(rng: random.Random) -> Employer:
    """Draw a company with the 12-character RFC and an impossible date of incorporation."""
    trade, invented = rng.choice(_EMPLOYERS)
    return Employer(
        name=f"{trade} {invented}",
        rfc=_complete_rfc(f"{invented[:3]}{_impossible_date(rng)}", rng),
    )


def _impossible_date(rng: random.Random) -> str:
    """YYMMDD with a day its month never has, in any year."""
    return f"{rng.randint(60, 99)}{rng.choice(_IMPOSSIBLE_DAYS)}"


def _complete_rfc(start: str, rng: random.Random) -> str:
    body = start + "".join(rng.choices(_LETTERS_AND_DIGITS, k=2))
    return body + rfc_check_digit(body)


def _first(pattern: re.Pattern[str], name: str) -> str:
    match = pattern.search(name)
    if match is None:
        raise ValueError("a name of the lists has no such letter")
    return match.group()
