"""What every AnswerWriter must do. To cover another writer, add it to WRITERS.

Each entry builds a writer whose provider answers with the given result.
"""

import json
import os
import socket
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import pytest

from app.core.answer_question import AnswerPolicyQuestion
from app.core.policy_answer import (
    AnswerDraft,
    Answered,
    AnswerWithheld,
    DraftCitation,
    WithheldAnswerReason,
)
from app.core.policy_document import Passage
from app.core.ports import AnswerRejected, AnswerWriter, RejectionCode
from app.core.receipt import ExtractionMeta
from app.infrastructure.answer_schema import ANSWER_PROMPT_VERSION
from app.infrastructure.anthropic_answer_writer import AnthropicAnswerWriter
from app.infrastructure.replay_answer_writer import (
    AnswerRecordingStore,
    RecordingAnswerWriter,
    ReplayAnswerWriter,
)
from app.infrastructure.spend_guard import SpendGuard
from app.settings import ANSWER_MODEL_IDS, BUDGET_MICRO_USD, MODEL_PRICES, Provider
from eval.corpus.build import DATA_DIR
from eval.wiring import RunNotApproved, approve, live_answer_writer
from tests.fakes import FakeAnswerWriter, FakePassageRetriever, StubMessagesClient, text_block

type Result = AnswerDraft | AnswerRejected
type Build = Callable[[Result], AnswerWriter]

# Clauses of no policy of this project, so that a live call cannot be a trial of a real question.
QUESTION = "¿A qué hora abre la biblioteca?"
SENT = (
    Passage(1, "Horario", "La biblioteca abre a las 9 horas de lunes a viernes."),
    Passage(2, "Préstamo de libros", "Cada persona puede llevar 3 libros a la vez."),
)
MODEL_ID = ANSWER_MODEL_IDS[Provider.ANTHROPIC]
META = ExtractionMeta(MODEL_ID, ANSWER_PROMPT_VERSION, 900, 300, 1_200)
CITATION = DraftCitation("1", "La biblioteca abre a las 9 horas")
ACCEPTED = AnswerDraft("Abre a las 9 horas.", (CITATION,), META)
REJECTED = AnswerRejected(RejectionCode.MALFORMED, META)


def fake(result: Result, directory: Path) -> AnswerWriter:
    return FakeAnswerWriter(result)


def replayed(result: Result, directory: Path) -> AnswerWriter:
    path = directory / "policy-answers.jsonl"
    recorder = RecordingAnswerWriter(FakeAnswerWriter(result), AnswerRecordingStore(path), "region")
    recorder.write(QUESTION, SENT)
    return ReplayAnswerWriter(AnswerRecordingStore(path), MODEL_ID)


def anthropic(result: Result, directory: Path) -> AnswerWriter:
    text = "not JSON"
    if isinstance(result, AnswerDraft):
        citations = [asdict(citation) for citation in result.citations]
        text = json.dumps({"answer": result.answer, "citations": citations})
    guard = SpendGuard(directory / "spend-ledger.json", MODEL_PRICES, BUDGET_MICRO_USD, "")
    return AnthropicAnswerWriter(
        StubMessagesClient(text_block(text)), guard, MODEL_ID, 16_000, 2_000
    )


def live_anthropic(result: Result, directory: Path) -> AnswerWriter:
    """The real service: one billable call per test, counted in the committed ledger.

    It runs only with `-m live` and NOMINA_ALLOW_SPEND=1, and each run needs its own approval.
    """
    if isinstance(result, AnswerRejected):
        pytest.skip("a real model cannot be asked to break the schema")
    try:
        approval = approve(Provider.ANTHROPIC, True, "", os.environ)
    except RunNotApproved as error:
        pytest.skip(str(error))
    store = AnswerRecordingStore(directory / "policy-answers.jsonl")
    return live_answer_writer(DATA_DIR, store, approval)


WRITERS = [
    pytest.param(fake, id="fake"),
    pytest.param(replayed, id="replay"),
    pytest.param(anthropic, id="anthropic"),
    pytest.param(live_anthropic, id="live-anthropic", marks=pytest.mark.live),
]


@pytest.fixture(params=WRITERS)
def build(request: pytest.FixtureRequest, tmp_path: Path) -> Build:
    return lambda result: request.param(result, tmp_path)


@pytest.fixture(autouse=True)
def no_network_and_no_credentials(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if request.node.get_closest_marker("live"):
        return

    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("a network connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)


def assert_complete(meta: ExtractionMeta) -> None:
    assert meta.model_id in ANSWER_MODEL_IDS.values()
    assert meta.prompt_version == ANSWER_PROMPT_VERSION
    assert min(meta.input_tokens, meta.output_tokens, meta.latency_ms) > 0


def test_an_answer_has_literal_quotes_of_the_passages_sent(build: Build) -> None:
    draft = build(ACCEPTED).write(QUESTION, SENT)

    assert isinstance(draft, AnswerDraft)
    assert draft.answer is not None
    assert "9" in draft.answer
    printed = {passage.id: passage.text for passage in SENT}
    assert draft.citations
    for citation in draft.citations:
        assert citation.quote in printed[citation.passage_id]
    assert_complete(draft.meta)


def test_a_rejection_keeps_its_code_and_its_cost(build: Build) -> None:
    rejected = build(REJECTED).write(QUESTION, SENT)

    assert isinstance(rejected, AnswerRejected)
    assert rejected.code is RejectionCode.MALFORMED
    assert_complete(rejected.meta)


def test_a_supported_answer_is_shown_with_any_writer(build: Build) -> None:
    use_case = AnswerPolicyQuestion(FakePassageRetriever(*SENT), build(ACCEPTED))

    outcome = use_case.execute(QUESTION).outcome

    assert isinstance(outcome, Answered)
    assert {citation.passage for citation in outcome.citations} == {SENT[0]}


def test_a_rejection_is_withheld_with_any_writer(build: Build) -> None:
    use_case = AnswerPolicyQuestion(FakePassageRetriever(*SENT), build(REJECTED))

    outcome = use_case.execute(QUESTION).outcome

    assert outcome == AnswerWithheld(WithheldAnswerReason.INVALID_RESPONSE)
