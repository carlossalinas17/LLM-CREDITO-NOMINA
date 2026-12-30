"""Build the adapters: the extractors and the answer writers (replay, and the real ones for an
approved run), and the policy retrievers."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from app.core.ports import TextEmbedder
from app.infrastructure.anthropic_answer_writer import AnthropicAnswerWriter
from app.infrastructure.anthropic_extractor import AnthropicExtractor, MessagesClient
from app.infrastructure.bedrock_extractor import BedrockExtractor, ConverseClient
from app.infrastructure.bm25_retriever import Bm25Retriever
from app.infrastructure.dense_retriever import DenseRetriever
from app.infrastructure.embedding_vectors import (
    CommittedEmbedder,
    CommittedThenLocal,
    VectorStore,
)
from app.infrastructure.hybrid_retriever import HybridRetriever
from app.infrastructure.local_embedder import EmbeddingModel, LocalEmbedder
from app.infrastructure.replay_answer_writer import (
    AnswerRecordingStore,
    RecordingAnswerWriter,
    ReplayAnswerWriter,
)
from app.infrastructure.replay_extractor import RecordingExtractor, RecordingStore, ReplayExtractor
from app.infrastructure.spend_guard import SpendGuard
from app.settings import (
    ANSWER_MODEL_IDS,
    ANTHROPIC_REGION,
    BEDROCK_REGION,
    BUDGET_MICRO_USD,
    EMBEDDING_INPUT_TOKENS,
    EMBEDDING_MODEL_FILES,
    EMBEDDING_MODEL_ID,
    EMBEDDING_MODEL_NAME,
    EMBEDDING_MODEL_REPOSITORY,
    EMBEDDING_MODEL_REVISION,
    EXTRACTION_MODEL_IDS,
    INPUT_MARGIN_TOKENS,
    MAX_OUTPUT_TOKENS,
    MODEL_PRICES,
    PASSAGES_SENT,
    READ_TIMEOUT_SECONDS,
    Provider,
)
from eval.policy_questions import load_policy


class RunNotApproved(Exception):
    """A real run was asked for without everything that approves it."""


class NoAnswerWriter(Exception):
    """A real run of policy questions was asked for from a provider that cannot answer them."""


@dataclass(frozen=True, slots=True)
class Approval:
    """Proof that `approve` accepted the run. The alert is the one that exists in AWS, and it
    is empty for the Anthropic API, whose external cap is the prepaid credit of the account."""

    provider: Provider
    budget_alert: str


def approve(
    provider: Provider, live: bool, budget_alert: str, environment: Mapping[str, str]
) -> Approval:
    """Ask for separate confirmations, so a copied command alone cannot spend."""
    alert = budget_alert.strip() if provider is Provider.BEDROCK else ""
    confirmations = {
        "--live": live,
        "NOMINA_ALLOW_SPEND=1": environment.get("NOMINA_ALLOW_SPEND") == "1",
    }
    if provider is Provider.BEDROCK:
        confirmations["--budget-alert <name>"] = bool(alert)
    missing = ", ".join(name for name, given in confirmations.items() if not given)
    if missing:
        raise RunNotApproved(f"the run is not approved; missing: {missing}")
    return Approval(provider, alert)


def recording_store(data_dir: Path) -> RecordingStore:
    return RecordingStore(data_dir / "recordings" / "extraction.jsonl")


def answer_store(data_dir: Path) -> AnswerRecordingStore:
    """The published file. It holds only answers to frozen questions."""
    return AnswerRecordingStore(data_dir / "recordings" / "policy-answers.jsonl")


def trial_answer_store(data_dir: Path) -> AnswerRecordingStore:
    return AnswerRecordingStore(data_dir / "recordings" / "policy-trials.jsonl")


def ledger_path(data_dir: Path) -> Path:
    return data_dir / "recordings" / "spend-ledger.json"


def spend_guard(data_dir: Path, approval: Approval) -> SpendGuard:
    """One ledger and one limit for every real call, whatever it asks for."""
    return SpendGuard(ledger_path(data_dir), MODEL_PRICES, BUDGET_MICRO_USD, approval.budget_alert)


def replay_extractor(store: RecordingStore, provider: Provider) -> ReplayExtractor:
    return ReplayExtractor(store, EXTRACTION_MODEL_IDS[provider])


def live_extractor(data_dir: Path, store: RecordingStore, approval: Approval) -> RecordingExtractor:
    """Build the extractor that spends. Its calls are recorded and counted in the ledger."""
    common = (
        spend_guard(data_dir, approval),
        EXTRACTION_MODEL_IDS[approval.provider],
        MAX_OUTPUT_TOKENS,
        INPUT_MARGIN_TOKENS,
    )
    if approval.provider is Provider.BEDROCK:
        bedrock = BedrockExtractor(bedrock_client(), *common)
        return RecordingExtractor(bedrock, store, BEDROCK_REGION)
    anthropic = AnthropicExtractor(anthropic_client(), *common)
    return RecordingExtractor(anthropic, store, ANTHROPIC_REGION)


def answer_model_id(provider: Provider) -> str:
    if provider not in ANSWER_MODEL_IDS:
        raise NoAnswerWriter(f"{provider} has no answer writer for the policy questions")
    return ANSWER_MODEL_IDS[provider]


def replay_answer_writer(store: AnswerRecordingStore, provider: Provider) -> ReplayAnswerWriter:
    return ReplayAnswerWriter(store, answer_model_id(provider))


def live_answer_writer(
    data_dir: Path, store: AnswerRecordingStore, approval: Approval
) -> RecordingAnswerWriter:
    """Build the writer that spends. Its calls are recorded and counted in the ledger."""
    writer = AnthropicAnswerWriter(
        anthropic_client(),
        spend_guard(data_dir, approval),
        answer_model_id(approval.provider),
        MAX_OUTPUT_TOKENS,
        INPUT_MARGIN_TOKENS,
    )
    return RecordingAnswerWriter(writer, store, ANTHROPIC_REGION)


@dataclass(frozen=True, slots=True)
class PolicyRetrievers:
    """The evaluation compares the three. Only the hybrid feeds the answers."""

    bm25: Bm25Retriever
    embeddings: DenseRetriever
    hybrid: HybridRetriever


def policy_retrievers(data_dir: Path) -> PolicyRetrievers:
    """Read the committed policy and vectors. No model is needed, and no call is made."""
    committed = CommittedEmbedder(vector_store(data_dir), EMBEDDING_MODEL_ID)
    return _retrievers(data_dir, committed, committed)


def policy_retriever(data_dir: Path) -> HybridRetriever:
    """The retriever of the evaluated answers. A question without a vector is an error."""
    return policy_retrievers(data_dir).hybrid


def answering_retriever(data_dir: Path) -> HybridRetriever:
    """The same retriever for any question: the local model embeds the ones without a vector."""
    committed = CommittedEmbedder(vector_store(data_dir), EMBEDDING_MODEL_ID)
    questions = CommittedThenLocal(committed, local_embedder())
    return _retrievers(data_dir, committed, questions).hybrid


def _retrievers(data_dir: Path, clauses: TextEmbedder, questions: TextEmbedder) -> PolicyRetrievers:
    policy = load_policy(data_dir)
    bm25 = Bm25Retriever(policy, PASSAGES_SENT)
    embeddings = DenseRetriever(policy, clauses, questions, PASSAGES_SENT)
    return PolicyRetrievers(bm25, embeddings, HybridRetriever((bm25, embeddings), PASSAGES_SENT))


def vector_store(data_dir: Path) -> VectorStore:
    return VectorStore(data_dir / "policy" / "embeddings.jsonl")


def local_embedder(download: bool = False) -> LocalEmbedder:
    """The model is not loaded here, but with the first text that it has to embed."""
    return LocalEmbedder(lambda: embedding_model(download), EMBEDDING_INPUT_TOKENS)


def embedding_model(download: bool = False) -> EmbeddingModel:
    """Load the local model. Without `download`, only from the files of an earlier download."""
    # Imported here because only the `embed` group has them installed.
    from fastembed import TextEmbedding
    from huggingface_hub import snapshot_download

    # Downloaded apart, because `fastembed` cannot ask for a revision. No token is sent.
    files = snapshot_download(
        EMBEDDING_MODEL_REPOSITORY,
        revision=EMBEDDING_MODEL_REVISION,
        allow_patterns=list(EMBEDDING_MODEL_FILES),
        local_files_only=not download,
        token=False,
    )
    model = TextEmbedding(
        EMBEDDING_MODEL_NAME, specific_model_path=files, providers=["CPUExecutionProvider"]
    )
    # A cast, because the package declares more parameters than the protocol.
    return cast(EmbeddingModel, model)


def anthropic_client() -> MessagesClient:
    # Imported here because only an approved run has the `live` group installed.
    import anthropic

    # The SDK finds the credentials in the environment. No retry: it could be charged again,
    # and the guard has counted one call.
    client = anthropic.Anthropic(timeout=READ_TIMEOUT_SECONDS, max_retries=0)
    # A cast, because the SDK declares each parameter and the protocol takes any.
    return cast(MessagesClient, client)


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
