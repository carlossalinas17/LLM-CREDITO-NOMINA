"""Configuration of the demo, passed to the core by whoever wires it."""

from enum import StrEnum
from pathlib import Path

from app.core.capacity import CapacityPolicy
from app.infrastructure.spend_guard import TokenPrice

# The corpus, the policy and the recordings, all synthetic.
DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic"
# Written when the image is built. A checkout has none.
COMMIT_FILE = Path(__file__).resolve().parents[1] / "COMMIT"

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
    """Who answers a real, billable call."""

    ANTHROPIC = "anthropic"
    BEDROCK = "bedrock"


class Mode(StrEnum):
    """How the demo runs. Upload and free text need a local mode, and a key only the live one."""

    PUBLIC = "public"
    LOCAL_REPLAY = "local_replay"
    LOCAL_LIVE = "local_live"


class Origin(StrEnum):
    """Where the reply of the model behind a result came from."""

    RECORDED = "recorded"
    LIVE = "live"
    NOT_CALLED = "not_called"


class ErrorCode(StrEnum):
    """Why the demo gave no result."""

    INVALID_REQUEST = "invalid_request"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    UNKNOWN_ITEM = "unknown_item"
    PUBLIC_DEMO = "public_demo"
    FORBIDDEN_REQUEST = "forbidden_request"
    TOO_LARGE = "too_large"
    PDF_TOO_LARGE = "pdf_too_large"
    XML_TOO_LARGE = "xml_too_large"
    TOO_MANY_PAGES = "too_many_pages"
    QUESTION_LENGTH = "question_length"
    QUESTION_TOO_LONG_FOR_MODEL = "question_too_long_for_model"
    INPUT_TOO_LONG = "input_too_long"
    NO_RECORDING = "no_recording"
    CALL_CAP_REACHED = "call_cap_reached"
    BUDGET_REACHED = "budget_reached"
    EMBEDDING_MODEL_MISSING = "embedding_model_missing"
    LIVE_CALL_FAILED = "live_call_failed"
    NOT_READY = "not_ready"
    INTERNAL_ERROR = "internal_error"


# The receipts of the corpus that the demo lists, in this order. `nomina-030` adds up, so only the
# comparison with its XML shows what was altered.
DEMO_SAMPLES = (
    "nomina-004",
    "nomina-001",
    "nomina-022",
    "nomina-025",
    "nomina-026",
    "nomina-030",
)

# Analyzed with their XML, as the evaluation does with them.
SAMPLES_WITH_XML = frozenset({"nomina-030"})

# What a local mode accepts. A larger input is refused before any call.
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 5
MAX_XML_BYTES = 1024 * 1024
MAX_QUESTION_CHARS = 300

# The whole body of a request. An upload has both files and up to 64 KB for the form around them.
MAX_UPLOAD_BODY_BYTES = MAX_PDF_BYTES + MAX_XML_BYTES + 64 * 1024
MAX_BODY_BYTES = 16 * 1024

# AWS denied the Bedrock quota on 2026-12-29, so the fallback of AGENTS.md is the default.
EXTRACTION_PROVIDER = Provider.ANTHROPIC

# A live run writes its recordings under the id of its provider, and a replay looks for that id.
EXTRACTION_MODEL_IDS = {
    Provider.ANTHROPIC: "claude-haiku-5-5",
    Provider.BEDROCK: "global.anthropic.claude-haiku-5-5",
}
# The policy questions. A provider that is not here has no answer writer.
ANSWER_MODEL_IDS = {Provider.ANTHROPIC: "claude-haiku-5-5"}
BEDROCK_REGION = "us-east-1"
ANTHROPIC_REGION = "workspace-default"  # the request names no region, so the workspace decides

# Kept after the recorded run of 2026-12-30: at most 1,535 output and 2,694 input tokens seen.
MAX_OUTPUT_TOKENS = 16_000  # what the model thinks counts too
INPUT_MARGIN_TOKENS = 2_000  # added to the size of the request, for what the service adds
READ_TIMEOUT_SECONDS = 300  # a call that is cut off may still be charged

# USD 5 in micro-USD, for the receipts and the policy questions together: they share one ledger, so
# what Milestone 1 spent counts here too.
BUDGET_MICRO_USD = 5_000_000

# The same ledger has 61 calls at the end of Milestone 2, and Milestone 3 makes at most 30 more,
# whatever they cost. The commands count too: with this number of calls, `eval record` stops.
MAX_LEDGER_CALLS = 61 + 30

# The price of `claude-haiku-5-5` below is the one for prompts of up to this many tokens. A longer
# prompt costs more, and the ledger would show less than what was spent, so the guard refuses every
# call whose estimate is over it.
MAX_PRICED_INPUT_TOKENS = 100_000

# Published prices, read on 2026-12-22, and on 2026-12-29 for the Anthropic API. USD 0.10 per
# million tokens is 100,000 micro-USD.
MODEL_PRICES = {
    "claude-haiku-5-5": TokenPrice(input=100_000, output=500_000),
    "global.anthropic.claude-haiku-5-5": TokenPrice(input=100_000, output=500_000),
    "us.anthropic.claude-haiku-5-5": TokenPrice(input=110_000, output=550_000),
    "global.anthropic.claude-sonnet-5-6": TokenPrice(input=2_000_000, output=10_000_000),
}

# How many clauses of the policy are sent with a question. A change makes the recordings stale.
PASSAGES_SENT = 5

# The local embedding model: `paraphrase-multilingual-MiniLM-L12-v2` in ONNX format, Apache 2.0.
# The id has the revision of the repository, so other weights are another model, and its vectors
# are stale. In this revision, the SHA-256 of `model_optimized.onnx` is
# 634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99.
EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_MODEL_REPOSITORY = "Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"
EMBEDDING_MODEL_REVISION = "faf4aa4225822f3bc6376869cb1164e8e3feedd0"
EMBEDDING_MODEL_FILES = (
    "model_optimized.onnx",
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
)
EMBEDDING_MODEL_ID = f"{EMBEDDING_MODEL_REPOSITORY}@{EMBEDDING_MODEL_REVISION}"
EMBEDDING_DIMENSIONS = 384
EMBEDDING_INPUT_TOKENS = 128  # the model ignores what comes after them
