"""Configuration of the demo, passed to the core by whoever wires it."""

from enum import StrEnum

from app.core.capacity import CapacityPolicy
from app.infrastructure.spend_guard import TokenPrice

# An invented policy, for illustration only: it belongs to no real lender.
# The codes are keys of the SAT catalog c_TipoDeduccion. ABONO, AHORRO, CUOTA and
# SEGURO are left out of the keywords on purpose: they are ambiguous or not a debt.
CAPACITY_POLICY = CapacityPolicy(
    cap_basis_points=4000,
    loan_codes=frozenset({"009", "010", "011"}),
    keyword_code="004",
    keyword_prefixes=("PRESTAM", "CREDIT", "FINANCIAM", "AMORTIZ", "ADEUD", "MUTUO"),
    keywords=frozenset({"PTMO", "CRED"}),
)


class Provider(StrEnum):
    """Who answers a real extraction call."""

    ANTHROPIC = "anthropic"
    BEDROCK = "bedrock"


# AWS denied the Bedrock quota on 2026-12-29, so the fallback of AGENTS.md is the default.
EXTRACTION_PROVIDER = Provider.ANTHROPIC

# A live run writes its recordings under the id of its provider, and a replay looks for that id.
EXTRACTION_MODEL_IDS = {
    Provider.ANTHROPIC: "claude-haiku-5-5",
    Provider.BEDROCK: "global.anthropic.claude-haiku-5-5",
}
BEDROCK_REGION = "us-east-1"
ANTHROPIC_REGION = "workspace-default"  # the request names no region, so the workspace decides

# Kept after the recorded run of 2026-12-30: at most 1,535 output and 2,694 input tokens seen.
MAX_OUTPUT_TOKENS = 16_000  # what the model thinks counts too
INPUT_MARGIN_TOKENS = 2_000  # added to the size of the request, for what the service adds
READ_TIMEOUT_SECONDS = 300  # a call that is cut off may still be charged

# USD 5 for the whole Milestone 1, in micro-USD.
BUDGET_MICRO_USD = 5_000_000

# Published prices, read on 2026-12-22, and on 2026-12-29 for the Anthropic API. USD 0.10 per
# million tokens is 100,000 micro-USD. The price of `claude-haiku-5-5` is the one for prompts of
# up to 100,000 tokens. A longer prompt costs more, but a receipt is far below that size.
MODEL_PRICES = {
    "claude-haiku-5-5": TokenPrice(input=100_000, output=500_000),
    "global.anthropic.claude-haiku-5-5": TokenPrice(input=100_000, output=500_000),
    "us.anthropic.claude-haiku-5-5": TokenPrice(input=110_000, output=550_000),
    "global.anthropic.claude-sonnet-5-6": TokenPrice(input=2_000_000, output=10_000_000),
}

# How many clauses of the policy are sent with a question. A change makes the recordings stale.
PASSAGES_SENT = 5
