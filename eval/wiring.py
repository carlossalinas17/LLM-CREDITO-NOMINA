"""Build the extractors: the replay for everything, and the real one for an approved run."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.infrastructure.bedrock_extractor import BedrockExtractor, ConverseClient
from app.infrastructure.replay_extractor import RecordingExtractor, RecordingStore, ReplayExtractor
from app.infrastructure.spend_guard import SpendGuard
from app.settings import (
    BEDROCK_REGION,
    BUDGET_MICRO_USD,
    EXTRACTION_MODEL_ID,
    INPUT_MARGIN_TOKENS,
    MAX_OUTPUT_TOKENS,
    MODEL_PRICES,
    READ_TIMEOUT_SECONDS,
)


class RunNotApproved(Exception):
    """A real run was asked for without everything that approves it."""


@dataclass(frozen=True, slots=True)
class Approval:
    """Proof that `approve` accepted the run. The alert is the one that exists in AWS."""

    budget_alert: str


def approve(live: bool, budget_alert: str, environment: Mapping[str, str]) -> Approval:
    """Ask for three separate confirmations, so a copied command alone cannot spend."""
    confirmations = {
        "--live": live,
        "NOMINA_ALLOW_SPEND=1": environment.get("NOMINA_ALLOW_SPEND") == "1",
        "--budget-alert <name>": bool(budget_alert.strip()),
    }
    missing = ", ".join(name for name, given in confirmations.items() if not given)
    if missing:
        raise RunNotApproved(f"the run is not approved; missing: {missing}")
    return Approval(budget_alert.strip())


def recording_store(data_dir: Path) -> RecordingStore:
    return RecordingStore(data_dir / "recordings" / "extraction.jsonl")


def replay_extractor(store: RecordingStore) -> ReplayExtractor:
    return ReplayExtractor(store, EXTRACTION_MODEL_ID)


def live_extractor(data_dir: Path, store: RecordingStore, approval: Approval) -> RecordingExtractor:
    """Build the extractor that spends. Its calls are recorded and counted in the ledger."""
    ledger = data_dir / "recordings" / "spend-ledger.json"
    guard = SpendGuard(ledger, MODEL_PRICES, BUDGET_MICRO_USD, approval.budget_alert)
    extractor = BedrockExtractor(
        bedrock_client(), guard, EXTRACTION_MODEL_ID, MAX_OUTPUT_TOKENS, INPUT_MARGIN_TOKENS
    )
    return RecordingExtractor(extractor, store, BEDROCK_REGION)


def bedrock_client() -> ConverseClient:
    # Imported here because only an approved run has the `live` group installed.
    import boto3
    from botocore.config import Config

    config = Config(
        region_name=BEDROCK_REGION,
        read_timeout=READ_TIMEOUT_SECONDS,
        # No retry: it could be charged again, and the guard has counted one call.
        retries={"total_max_attempts": 1},
    )
    client: ConverseClient = boto3.client("bedrock-runtime", config=config)
    return client
