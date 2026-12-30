"""What only the evaluation wires: the trial answers and the real calls that are recorded.

The other builders are in `app.composition` and are offered here too. A test that replaces one of
them has to replace it there, because that is where it is looked up.
"""

from pathlib import Path

from app.composition import Approval as Approval
from app.composition import NoAnswerWriter as NoAnswerWriter
from app.composition import PolicyRetrievers as PolicyRetrievers
from app.composition import RunNotApproved as RunNotApproved
from app.composition import answer_model_id as answer_model_id
from app.composition import answer_store as answer_store
from app.composition import answering_retriever as answering_retriever
from app.composition import anthropic_answer_writer, anthropic_extractor
from app.composition import anthropic_client as anthropic_client
from app.composition import approve as approve
from app.composition import embedding_model as embedding_model
from app.composition import ledger_path as ledger_path
from app.composition import local_embedder as local_embedder
from app.composition import policy_retriever as policy_retriever
from app.composition import policy_retrievers as policy_retrievers
from app.composition import recording_store as recording_store
from app.composition import replay_answer_writer as replay_answer_writer
from app.composition import replay_extractor as replay_extractor
from app.composition import spend_guard as spend_guard
from app.composition import vector_store as vector_store
from app.infrastructure.bedrock_extractor import BedrockExtractor, ConverseClient
from app.infrastructure.replay_answer_writer import AnswerRecordingStore, RecordingAnswerWriter
from app.infrastructure.replay_extractor import RecordingExtractor, RecordingStore
from app.settings import (
    ANTHROPIC_REGION,
    BEDROCK_REGION,
    EXTRACTION_MODEL_IDS,
    INPUT_MARGIN_TOKENS,
    MAX_OUTPUT_TOKENS,
    READ_TIMEOUT_SECONDS,
    Provider,
)


def trial_answer_store(data_dir: Path) -> AnswerRecordingStore:
    return AnswerRecordingStore(data_dir / "recordings" / "policy-trials.jsonl")


def live_extractor(data_dir: Path, store: RecordingStore, approval: Approval) -> RecordingExtractor:
    """Build the extractor that spends. Its calls are recorded and counted in the ledger."""
    guard = spend_guard(data_dir, approval)
    if approval.provider is Provider.BEDROCK:
        bedrock = BedrockExtractor(
            bedrock_client(),
            guard,
            EXTRACTION_MODEL_IDS[approval.provider],
            MAX_OUTPUT_TOKENS,
            INPUT_MARGIN_TOKENS,
        )
        return RecordingExtractor(bedrock, store, BEDROCK_REGION)
    return RecordingExtractor(anthropic_extractor(guard), store, ANTHROPIC_REGION)


def live_answer_writer(
    data_dir: Path, store: AnswerRecordingStore, approval: Approval
) -> RecordingAnswerWriter:
    """Build the writer that spends. Its calls are recorded and counted in the ledger."""
    writer = anthropic_answer_writer(spend_guard(data_dir, approval), approval.provider)
    return RecordingAnswerWriter(writer, store, ANTHROPIC_REGION)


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
