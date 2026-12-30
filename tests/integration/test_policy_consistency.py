"""The credit policy says what the code does, and the question files fit the policy.

The invented figures (tenure, amounts, terms, rate) have no counterpart in the code. They are
reviewed by a person.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import replace

import pytest

from app.core.capacity import (
    CapacityCalculated,
    CapacityPolicy,
    discount_capacity,
    existing_loans,
)
from app.core.money import Money
from app.core.policy_document import Passage, parse_policy
from app.core.receipt import LineKind, PayrollLine, Receipt
from app.core.review import ReviewOutcome
from app.core.words import folded_words
from app.settings import CAPACITY_POLICY
from eval.corpus.build import DATA_DIR
from eval.policy_facts import states
from eval.policy_questions import (
    EXAMPLE_HEADING,
    clause_headed,
    load_policy,
    load_questions,
    load_trial_questions,
)
from tests.receipts import CLEAN_RECEIPT

FICTITIOUS = "Documento ficticio"
NO_APPROVAL = "El cálculo no aprueba el crédito"
CAP = "Tope de descuento"
PERIOD = "Periodo del cálculo"
ROUNDING = "Redondeo"
LOANS = "Préstamos vigentes"
NOT_LOANS = "Conceptos que no son préstamos"
NO_AMOUNT = "Casos sin monto calculado"


@pytest.fixture(scope="module")
def policy() -> tuple[Passage, ...]:
    return load_policy(DATA_DIR)


def receipt_with(net_pay: Money, *deductions: tuple[str, str, Money]) -> Receipt:
    lines = tuple(
        PayrollLine(LineKind.DEDUCTION, concept, amount, code)
        for code, concept, amount in deductions
    )
    return replace(
        CLEAN_RECEIPT, net_pay=replace(CLEAN_RECEIPT.net_pay, value=net_pay), lines=lines
    )


def check_cap(policy: Sequence[Passage], rule: CapacityPolicy) -> None:
    percentages = re.findall(r"([0-9.,]+) ?%", clause_headed(policy, CAP).text)

    assert [float(percentage) * 100 for percentage in percentages] == [rule.cap_basis_points]


def check_loan_codes(policy: Sequence[Passage], rule: CapacityPolicy) -> None:
    """One sentence has the codes that always count, and another the one that needs a concept."""
    sentences = clause_headed(policy, LOANS).text.split(". ")
    codes = {
        states(sentence, ["solo por su concepto"]): set(re.findall(r"\b[0-9]{3}\b", sentence))
        for sentence in sentences
    }

    assert codes == {False: rule.loan_codes, True: {rule.keyword_code}}


def check_loan_concepts(policy: Sequence[Passage], rule: CapacityPolicy) -> None:
    words = folded_words(clause_headed(policy, LOANS).text)

    unstated = [
        prefix
        for prefix in rule.keyword_prefixes
        if not any(word.startswith(prefix) for word in words)
    ]
    assert unstated == []
    assert rule.keywords <= set(words)


def check_example(policy: Sequence[Passage], rule: CapacityPolicy) -> None:
    printed = re.findall(r"[0-9,]+\.[0-9]{2}", clause_headed(policy, EXAMPLE_HEADING).text)
    amounts = [amount for text in printed if (amount := Money.from_text(text))]
    assert len(amounts) == len(printed) == 3
    net_pay, loans, capacity = amounts

    result = discount_capacity(
        receipt_with(net_pay, ("010", "CRÉDITO", loans)), ReviewOutcome(findings=()), rule
    )

    assert isinstance(result, CapacityCalculated)
    assert result.amount == capacity


CHECKS = [check_cap, check_loan_codes, check_loan_concepts, check_example]


@pytest.mark.parametrize("check", CHECKS)
def test_the_policy_states_the_configured_rule(
    policy: tuple[Passage, ...], check: Callable[..., None]
) -> None:
    check(policy, CAPACITY_POLICY)


def test_the_example_is_the_agreed_one(policy: tuple[Passage, ...]) -> None:
    text = clause_headed(policy, EXAMPLE_HEADING).text

    assert re.findall(r"[0-9,]+\.[0-9]{2}", text) == ["10,000.00", "2,000.00", "2,800.00"]


@pytest.mark.parametrize(
    ("check", "printed", "changed"),
    [
        (check_cap, "40%", "45%"),
        (check_cap, "40%", "40% o 50%"),
        (check_loan_codes, "010", "012"),
        (check_loan_codes, "004", "009"),
        (check_loan_concepts, "adeudo", "retardo"),
        (check_example, "2,800.00", "2,800.01"),
    ],
)
def test_a_document_that_states_another_rule_fails(
    check: Callable[..., None], printed: str, changed: str
) -> None:
    document = (DATA_DIR / "policy" / "politica-credito.md").read_text(encoding="utf-8")
    assert printed in document

    with pytest.raises(AssertionError):
        check(parse_policy(document.replace(printed, changed)), CAPACITY_POLICY)


@pytest.mark.parametrize(
    ("check", "changes"),
    [
        (check_cap, {"cap_basis_points": 3500}),
        (check_loan_codes, {"loan_codes": frozenset({"009", "010"})}),
        (check_loan_codes, {"keyword_code": "005"}),
        (check_loan_concepts, {"keyword_prefixes": ("PRESTAM", "HIPOTEC")}),
        (check_loan_concepts, {"keywords": frozenset({"PTMO", "HIP"})}),
        (check_example, {"cap_basis_points": 3500}),
    ],
)
def test_a_changed_configuration_fails(
    policy: tuple[Passage, ...], check: Callable[..., None], changes: dict[str, object]
) -> None:
    changed: CapacityPolicy = replace(CAPACITY_POLICY, **changes)  # type: ignore[arg-type]

    with pytest.raises(AssertionError):
        check(policy, changed)


@pytest.mark.parametrize(
    ("heading", "statements"),
    [
        (FICTITIOUS, ["Esta política es ficticia"]),
        (NO_APPROVAL, ["no aprueba ni rechaza un crédito"]),
        (
            CAP,
            [
                "del neto a pagar más los descuentos vigentes por préstamos",
                "nunca es menor que cero",
            ],
        ),
        (PERIOD, ["periodo de pago del recibo", "nunca se convierte a un monto mensual"]),
        (ROUNDING, ["una sola vez, al centavo"]),
        (NOT_LOANS, ["ahorro", "cuotas", "seguros", "no se consideran préstamos por su nombre"]),
        (NO_AMOUNT, ["nómina extraordinaria", "un dato obligatorio está en revisión"]),
    ],
)
def test_a_rule_without_figures_has_its_own_clause(
    policy: tuple[Passage, ...], heading: str, statements: list[str]
) -> None:
    text = clause_headed(policy, heading).text

    assert [statement for statement in statements if not states(text, [statement])] == []


def test_the_concepts_that_the_policy_excludes_are_not_loans_for_the_code(
    policy: tuple[Passage, ...],
) -> None:
    named = re.findall(r"\b[A-Z]{4,}\b", clause_headed(policy, NOT_LOANS).text)
    amount = Money(50_000)
    receipt = receipt_with(
        amount, *((CAPACITY_POLICY.keyword_code, name, amount) for name in named)
    )

    assert named == ["AHORRO", "CUOTA", "SEGURO"]
    assert existing_loans(receipt, CAPACITY_POLICY) == Money(0)


def test_the_committed_question_files_fit_the_policy() -> None:
    assert len(load_questions(DATA_DIR)) == 20
    assert len(load_trial_questions(DATA_DIR)) in (3, 4)
