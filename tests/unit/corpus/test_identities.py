"""Synthetic identities: valid for the SAT patterns, impossible as real people or companies."""

import random
from datetime import date

import pytest

from app.core.identifiers import curp_problem, rfc_problem
from eval.corpus.identities import synthetic_employee, synthetic_employer

_RNG = random.Random(20261122)
EMPLOYEES = [synthetic_employee(_RNG) for _ in range(200)]
EMPLOYERS = [synthetic_employer(_RNG) for _ in range(200)]


def assert_impossible(yymmdd: str) -> None:
    """The identifier does not state the century, so the date must not exist in either."""
    year, month, day = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:])
    for century in (1900, 2000):
        with pytest.raises(ValueError, match="day"):
            date(century + year, month, day)


def test_every_employee_has_valid_identifiers_with_the_same_impossible_birth_date() -> None:
    for employee in EMPLOYEES:
        assert len(employee.rfc) == 13
        assert rfc_problem(employee.rfc) is None  # the check digit included
        assert curp_problem(employee.curp) is None
        assert employee.curp[:10] == employee.rfc[:10]
        assert_impossible(employee.rfc[4:10])


def test_the_identifiers_of_an_employee_start_with_the_letters_of_the_name() -> None:
    for employee in EMPLOYEES:
        given, paternal, maternal = employee.name.split()
        assert employee.rfc[0] + employee.rfc[2:4] == paternal[0] + maternal[0] + given[0]


def test_every_employer_has_a_company_rfc_with_an_impossible_date() -> None:
    for employer in EMPLOYERS:
        assert len(employer.rfc) == 12
        assert rfc_problem(employer.rfc) is None
        assert_impossible(employer.rfc[3:9])


def test_identities_vary_and_depend_only_on_the_seed() -> None:
    assert len({employee.rfc for employee in EMPLOYEES}) == len(EMPLOYEES)
    assert len({employer.rfc for employer in EMPLOYERS}) == len(EMPLOYERS)
    assert synthetic_employee(random.Random(7)) == synthetic_employee(random.Random(7))
    assert synthetic_employer(random.Random(7)) == synthetic_employer(random.Random(7))
