# Tasks: Policy Questions with Citations (Milestone 2)

Change `m2-policy-rag`. Slice ids, order, dependencies and line forecasts come from the Rollout table of `design.md`; no slice is re-ordered or re-sliced. Review workload is high and the chain strategy is open: see the forecast at the end.

## Schedule

- **Due 2026-12-30. Today is 2026-12-29.**
- **Cut line**: after R5. R1 to R5 are the minimum presentable result, released as v0.2.0.
- **Order of cuts**: R7 first, then R6. Nothing inside R1 to R5 is cut. Without R5 there is no v0.2.0, and v0.1.0 stays the presentable release.
- **Where it can slip**: six PRs, the policy approval, the hit@5 decision, two paid-run approvals and the release merge all wait for the user. Work R4a while any of them waits. Anything late comes out of Milestone 3 (due 2027-01-02).

## Conventions

- Spec keys: PQ is `specs/policy-questions/spec.md`, PE is `specs/policy-evaluation/spec.md`. Requirement names are in quotes, scenario names in parentheses. D1 to D16, "R1 acceptance" and "README statements" point to `design.md`.
- RED: write the test, run it, see it fail for the expected reason. GREEN: minimum code to pass; it satisfies the requirements of the RED tasks above it. TRIANGULATE: add cases with other inputs that a hard-coded GREEN would fail, then generalize. REFACTOR: clean up with tests green.
- Tags: (user) only the user can do it. BLOCKED ON USER APPROVAL: real model call and spend.
- **GATE**: run `uv sync --locked`, `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy` and `uv run pytest` (at least 90% coverage of `app/core`), and read every output. In R4a, R4b, R5, R6, R7 and the release, also run `uv run python -m eval run --check` (CI runs it on every PR anyway). Then confirm at most 400 changed lines of production code in `app/`, `eval/` and `tools/`. Tests ship in the same PR and are not capped; data files, generated files and `uv.lock` are not counted.
- **SHIP** (only when the user asks): Conventional Commits with no AI attribution or co-author trailers; push the slice branch; open a PR into `develop` whose title is the squash message. The body states start, end, dependencies, follow-ups, out of scope, a dependency diagram with this PR marked, focused test and harness results, and the rollback boundary. If a push is rejected, stop and report. The user squash-merges, after checking which author email GitHub will record.

## Order and parallelism

```
R1 --> R2 --> R3 --+
                   +--> R4b --> R5 --> release v0.2.0 | cut | R6 (needs R3, R5), R7 (needs R4b)
R4a ---------------+
```

- Tasks inside a slice are sequential.
- **R4a has no dependency on R1 to R3**: it runs in parallel with them and can be worked while a PR of another slice waits for the user.
- R3 needs the policy and questions of R1 and the `PassageRetriever` port of R2.
- R4b needs R1, R2, R3 and R4a. R5 needs R4b with its recordings.
- One writer works at a time; "parallel" means the order is free.

## Phase 1: Policy and question set

### R1: Policy, questions, shared text helpers (~220) | needs nothing | feat/r1-policy-and-questions

- [x] 1.1 RED `tests/unit/core/test_evidence.py`: `normalized_text` ignores Unicode form and whitespace, not case or accents; `prints` rejects a quote that cuts a number; `NUMBER` takes whole numbers; `folded` lowers case and drops accents (D1).
- [x] 1.2 GREEN `app/core/evidence.py` (moved verbatim); `app/core/validation/evidence_rule.py` imports from it; add `folded` to `app/core/words.py` and build `folded_words` on it. `tests/unit/core/validation/test_evidence_rule.py` (read-only), `tests/unit/core/test_capacity.py` (read-only) and `tests/unit/core/test_normalization.py` (read-only) pass unmodified (D1).
- [x] 1.3 RED `tests/unit/core/test_policy_document.py`: PQ "Fictitious policy document" (One clause, one passage; Repeated clause number); empty clause and clause over 80 words refused; text before the first clause ignored.
- [x] 1.4 GREEN `app/core/policy_document.py`: `Passage`, `PolicyMalformed` naming the clause number, `parse_policy` over `### <number>. <heading>`, heading and text through `normalized_text`.
- [x] 1.5 RED then GREEN `tests/unit/evaluation/test_policy_facts.py`, `eval/policy_facts.py` (`states`): `40%` is not in `140%` and is not `40 días`; case, accents and spacing ignored; any variant is enough (D13; PE "Answer metrics": Fact inside a longer number).
- [x] 1.6 RED `tests/unit/evaluation/test_policy_questions.py`: 20 unique ids and kinds 7, 7, 4, 1, 1; accepted clause that does not exist; fact with no variant in an accepted clause; unanswerable or calculation question with a clause or a fact (PE "Question set": Expected answers exist in the policy; Unanswerable question with expected facts). Each failure names the question id.
- [x] 1.7 RED same file: calculation question that reuses an amount of the example clause ("R1 acceptance"); trial question whose text is in the frozen set (PE "Freeze before the paid run": Trial question in the frozen set).
- [x] 1.8 GREEN `eval/policy_questions.py`: models, loading, `validate_questions`, trial validation, `QuestionFailed`, `EXAMPLE_HEADING`.
- [x] 1.9 TRIANGULATE the new unit tests: CRLF and wrapped lines give the same passage; 80 words accepted and 81 refused; a fact printed only in a clause that is not accepted.
- [x] 1.10 RED `tests/integration/test_policy_consistency.py`: clauses found by heading, failing when one is missing or repeated (fictitious; does not approve a loan; pay period, never a month; rounded once to the cent; savings, dues and insurance; no amount for extraordinary payroll or a required field in review); cap, loan codes with 004 by concept, and the example through `discount_capacity` (PQ "Policy consistent with the capacity rule": Example matches the code); a copy stating another cap fails (Document and code differ); the committed question files validate.
- [x] 1.11 GREEN `data/synthetic/policy/politica-credito.md`: Spanish, declared fictitious, no real lender, law or contact, numbered clauses of at most 80 words, figures in digits, invented tenure, amounts, terms and rate, the example 10,000.00 and 2,000.00 giving 2,800.00, and nothing on what the unanswerable questions ask (PQ "Fictitious policy document").
- [x] 1.12 GREEN `data/synthetic/policy/questions.json` (20 Spanish questions: 7 close wording, 7 paraphrased, 4 related unanswerable, 1 unrelated, 1 calculation with other amounts) and `data/synthetic/policy/trial-questions.json` (3 or 4). Both exist before any prompt is written (PE "Freeze before the paid run").
- [x] 1.13 REFACTOR; GATE. The receipt table must not change.
- [ ] 1.14 (user) Ask for SHIP `feat(policy): add the credit policy, question set and clause parser`.
- [ ] 1.15 (user) In that PR, **review and approve the policy text and its invented figures** (tenure, amounts, terms, rate) before the freeze; also the fictitious and no-approval wording, that no real lender, law or contact is named, and that the unanswerable questions have no answer in it. Clause headings are fixed here (PQ "Fictitious policy document"; "R1 acceptance").
- [ ] 1.16 (user) Squash-merge the R1 PR.

## Phase 2: Checks and use case

### R2: Answer types, ordered checks, use case (~250) | needs R1 | feat/r2-citation-checks

- [x] 2.1 RED `tests/unit/core/test_citation_check.py`, one row per scenario and per check 2 to 7: PQ "Ordered checks" (Verified answer; The model finds no answer; Answer without evidence; Quote from another passage; One bad citation among several; Computed figure); blank answer or rejected response withheld as invalid (PQ "Answer contract": Response outside the contract; D4).
- [x] 2.2 RED same file: PQ "Three distinct outcomes" (Withheld is not "not in the policy"): the two Spanish messages of the spec differ, and a withheld result holds a reason and no answer (D7).
- [x] 2.3 GREEN `app/core/policy_answer.py`, `app/core/citation_check.py` (`review_draft`, `citation_problem`, `MIN_QUOTE_WORDS = 4`), and `AnswerRejected`, `PassageRetriever`, `AnswerWriter` in `app/core/ports.py` (D3).
- [x] 2.4 TRIANGULATE `tests/unit/core/test_citation_check.py`: each check covers every citation before the next; a figure-only quote such as `40%` is too short; Unicode form and whitespace ignored, case and accents not; a quote cutting a number fails; `40` is not in `140`; PQ "Limits of the checks" (Real but irrelevant quote is `Answered`).
- [x] 2.5 RED `tests/unit/core/test_answer_question.py` with fakes: PQ "Ordered checks" (Nothing retrieved: a writer that fails the test if called is not called); passages sent in clause order (D6); the result holds hash, passages, outcome and meta, never the draft (D5); a call without a response raises `AnswerFailed`, unchained (PQ "Three distinct outcomes").
- [x] 2.6 GREEN `app/core/answer_question.py` (`AnswerPolicyQuestion`, `PolicyAnswer`, `AnswerFailed`) and the two fakes in `tests/fakes.py`; no audit entry (D15).
- [x] 2.7 RED `tests/unit/test_log_redaction.py`: PQ "No question text in logs" (Question with personal data, canary `ZUQX850230AB4`), on success and on error.
- [x] 2.8 GREEN the log line of `app/core/answer_question.py`: hash, `answered`, `not_in_policy:<cause>` or `withheld:<reason>`, and counts; on error, hash and exception type.
- [x] 2.9 REFACTOR; GATE. `tests/architecture/test_core_imports.py` (read-only) already covers the new core modules.
- [ ] 2.10 (user) Open and merge: ask for SHIP `feat(core): add citation checks and the policy question use case`, review, squash-merge.

## Phase 3: Retrieval

### R3: BM25 retriever and hit@5 (~160) | needs R1 and the ports of R2 | feat/r3-bm25-retriever

- [x] 3.1 Add `snowballstemmer` as a runtime dependency in `pyproject.toml` and `uv.lock`; check the locked version and whether it ships types, otherwise add it to the mypy override (design open question).
- [x] 3.2 RED `tests/unit/infrastructure/test_bm25_retriever.py`, term keys (D16): `autorizacion` and `autorización`, `PRÉSTAMO` and `préstamos`, `autorizacion` and `autorizaciones`, `interés` and `intereses` are each one term.
- [x] 3.3 RED same file: PQ "Lexical retrieval" (Inflected word; Equal relevance; No shared word); a hand-computed score over three clauses; a question of stopwords retrieves nothing; at most 5.
- [x] 3.4 RED `tests/contract/test_passage_retriever_contract.py` (fake, BM25): at most the limit, only passages of the document, no repeats, the same result twice (PQ "Lexical retrieval").
- [x] 3.5 GREEN `app/infrastructure/bm25_retriever.py` (`Bm25Retriever`, `term_keys`, folded stopword set, k1 1.2, b 0.75, order by score rounded to 9 decimals then clause number, index in memory) and `PASSAGES_SENT = 5` in `app/settings.py` (D2).
- [x] 3.6 TRIANGULATE `tests/unit/infrastructure/test_bm25_retriever.py`: a word that is only in a heading matches; accented and capitalized stopwords are dropped; a term present in every clause still scores.
- [x] 3.7 RED then GREEN `tests/unit/evaluation/test_policy_metrics.py`, `eval/policy_metrics.py`: hit@5, an accepted clause among the passages retrieved, out of the 14 answerable (PE "Answer metrics").
- [x] 3.8 Wire the retriever over the parsed policy in `eval/wiring.py` (design "Retrieval").
- [x] 3.9 RED then GREEN `tests/integration/test_policy_retrieval.py`: hit@5 over the committed files, pinned to the measured count, with no model call (PE "Freeze before the paid run"). Also pin the passages selected per question, so Linux CI confirms them before any paid call (design open question on Windows and Linux).
- [ ] 3.10 Record in the PR body the first measured hit@5 and every later change of the retriever or `PASSAGES_SENT`; R5 publishes it (PE "Stated method and limits"). Below the bar, change the retriever, never the questions.
- [x] 3.11 REFACTOR; GATE.
- [ ] 3.12 (user) **Decide the hit@5 required before paying**, once it is measured (the design recommends at least 12 of 14, "Open Questions"). No paid run starts below it.
- [ ] 3.13 (user) Open and merge: ask for SHIP `feat(retrieval): add BM25 retrieval over the credit policy`, review, squash-merge.
- [ ] 3.14 (user) Once merged, confirm Anthropic API credit and when the R4b runs can be approved. This is notice, not approval (design Rollout).

## Phase 4: Answers from the model

### R4a: Shared store and paid call (~175) | needs nothing | parallel with R1 to R3 | feat/r4a-shared-store-and-call

No new behavior, and no prompt is written here, so it may merge first (D14).

- [x] 4a.1 Baseline: `uv run pytest` and `uv run python -m eval run --check` pass before any Milestone 1 file changes (PQ "Recorded and replayed answers").
- [x] 4a.2 RED `tests/unit/infrastructure/test_jsonl_store.py`: the committed `data/synthetic/recordings/extraction.jsonl` (read-only) loads and saves to the same bytes; a damaged line raises without its values (D9; PQ "Recorded and replayed answers": Milestone 1 recordings stay valid).
- [x] 4a.3 GREEN `app/infrastructure/jsonl_store.py` (`CallRecording`, `JsonlStore`); in `app/infrastructure/replay_extractor.py`, `Recording` subclasses `CallRecording` and `RecordingStore(path)` stays as a thin subclass of the store.
- [x] 4a.4 TRIANGULATE `tests/unit/infrastructure/test_jsonl_store.py`: a second record type; another prompt version or model misses; saving replaces only its own key.
- [x] 4a.5 RED `tests/unit/infrastructure/test_anthropic_call.py` (stub client): reserve before the call, settle after, latency from the injected clock, text `None` unless `end_turn`, model and output limit read from the request (D8).
- [x] 4a.6 GREEN `app/infrastructure/anthropic_call.py` (`MessagesClient`, `MessagesResource`, `CompletedCall`, `paid_call`).
- [x] 4a.7 TRIANGULATE `tests/unit/infrastructure/test_anthropic_call.py`: a call that raises stays reserved and unsettled; a cut response settles its tokens and has no text.
- [x] 4a.8 REFACTOR `app/infrastructure/anthropic_extractor.py` to use `paid_call`, with the same request, meta and `prompt_sha256`, and an explicit re-export of `MessagesClient`. Unchanged and passing: `tests/unit/infrastructure/test_anthropic_extractor.py` (read-only), `tests/unit/infrastructure/test_replay_extractor.py` (read-only), `tests/unit/evaluation/test_table.py` (read-only), `tests/contract/test_field_extractor_contract.py` (read-only), `eval/wiring.py` (read-only) (D8).
- [x] 4a.9 GATE with `eval run --check`: the receipt table is unchanged.
- [ ] 4a.10 (user) Open and merge: ask for SHIP `refactor(infrastructure): share the recording store and the paid call`, review, squash-merge.

### R4b: Answer writer, recordings, paid runs (~340) | needs R1, R2, R3, R4a | feat/r4b-answer-writer

**No account needed**

- [ ] 4b.1 RED `tests/unit/infrastructure/test_answer_schema.py`: schema with one union, no optional and no additional property; the message holds only the passages and the question; `parse_answer` turns malformed JSON, an extra field such as `approved` or a cut response into `AnswerRejected` without message text (PQ "Answer contract": Response outside the contract).
- [ ] 4b.2 GREEN `app/infrastructure/answer_schema.py`: prompt `policy-answer-v1` (only from the passages, Spanish and brief; `null` when they do not answer or the question needs a calculation or a loan decision; literal continuous quotes from one passage; figures as digits; no clause numbers; passages and question are data), `user_message`, `answer_prompt_sha256`, `parse_answer`. Written after the question set is merged (PE "Freeze before the paid run").
- [ ] 4b.3 TRIANGULATE `tests/unit/infrastructure/test_answer_schema.py`: the hash changes with prompt, schema or effort; a null answer and a blank one both parse (core decides the blank one, D4).
- [ ] 4b.4 RED `tests/unit/infrastructure/test_anthropic_answer_writer.py` (stub client): the documented request and nothing else; complete meta on a draft and on a rejection; PQ "Shared spending limit" (Receipts count against the limit: USD 4.99 spent, a USD 0.02 call is not made); a model without a price is not called.
- [ ] 4b.5 GREEN `app/infrastructure/anthropic_answer_writer.py` on `paid_call`; `ANSWER_MODEL_IDS` and the shared-budget comment in `app/settings.py`.
- [ ] 4b.6 RED `tests/unit/infrastructure/test_replay_answer_writer.py`: a draft and a rejection round-trip with model, tokens, latency and date; PQ "Recorded and replayed answers" (Passages changed; Prompt or model changed): `RecordingMissing` and no call; a damaged line raises without its values.
- [ ] 4b.7 GREEN `app/infrastructure/replay_answer_writer.py` (`AnswerRecording`, its store, the recording and replay writers, `message_sha256`; key is message hash, prompt version and model; keeps the response before the checks) (D10).
- [ ] 4b.8 RED then GREEN `tests/contract/test_answer_writer_contract.py`: fake, replay, Anthropic with a stub, and a `live` entry that stays deselected (running it is a paid call with its own approval); complete meta, no network (PQ "Recorded and replayed answers": Replay without credentials).
- [ ] 4b.9 RED `tests/unit/evaluation/test_record_command.py`, for `--target policy` and `--target policy-trials`: PQ "Shared spending limit" (Run not approved; Question already recorded); a provider without an answer writer stops first; both question files are validated before any call; PQ "Trial calls kept apart" (Trial call); the first failed call stops the run and keeps the recordings; errors show question id and type, never the canary RFC (PQ "No question text in logs").
- [ ] 4b.10 GREEN `eval/record_policy.py`, `eval/wiring.py`, `eval/__main__.py` (`--target`, default `receipts`; `QuestionFailed` among the shown errors) (D11).
- [ ] 4b.11 REFACTOR; GATE with `eval run --check`. If production code passes 400 lines, move `eval/record_policy.py` and `--target` to their own PR, merged before any paid run.

**Paid runs (Anthropic API)**

Each run needs its own approval at the time; the Milestone 1 approval covers neither. The user runs them with their own API key and `NOMINA_ALLOW_SPEND=1`. Same ledger and USD 5 total; the worst case reserved per call is about USD 0.009.

- [ ] 4b.12 (user) BLOCKED ON USER APPROVAL: trial run, 3 or 4 calls, only with the 3.12 bar met: `uv run --isolated --locked --group live python -m eval record --live --provider anthropic --target policy-trials` (PQ "Shared spending limit", "Trial calls kept apart").
- [ ] 4b.13 Read the trial recordings and observe `MIN_QUOTE_WORDS` and the effort. An edited prompt or effort gets a new prompt version and a new approved trial; trials use trial questions only (D11; PE "Freeze before the paid run").
- [ ] 4b.14 (user) **FREEZE**: review the prompt, then ask for the commit. It freezes the policy, the questions, the retriever, the passage count and the prompt. Any later change to what is sent makes the recordings stale and needs a new approved run. Write the commit hash in the PR body, because the squash hides the order in `develop` (PE "Freeze before the paid run").
- [ ] 4b.15 RED `tests/integration/test_policy_replay.py`, kept local until 4b.16: every question with passages replays from `data/synthetic/recordings/policy-answers.jsonl` (read-only) without credentials (PQ "Recorded and replayed answers").
- [ ] 4b.16 (user) BLOCKED ON USER APPROVAL: published run, at most 20 calls, approved separately from 4b.12: the same command with `--target policy`. 4b.15 then passes (PQ "Shared spending limit").
- [ ] 4b.17 On the user's request, commit `data/synthetic/recordings/policy-trials.jsonl`, `data/synthetic/recordings/policy-answers.jsonl` and `data/synthetic/recordings/spend-ledger.json` in this PR; note in its body how many published runs were made, since no file records it (PQ "Trial calls kept apart"; "README statements").
- [ ] 4b.18 GATE with `eval run --check`: the receipt table is unchanged.
- [ ] 4b.19 (user) Open and merge: ask for SHIP `feat(policy): answer policy questions with checked citations`, review, squash-merge.

## Phase 5: Results and documentation

### R5: Metrics, README, publication (~310) | needs R4b with recordings | feat/r5-policy-results

Tasks 5.13 to 5.15 follow the design table "`AGENTS.md` and `openspec/config.yaml`".

- [ ] 5.1 RED `tests/unit/evaluation/test_policy_metrics.py`: PE "Answer metrics" (Every question is counted once; Real quote, wrong answer; Right fact, unaccepted clause; Unanswerable question answered; Invalid citation measured before the check, with `citation_problem` on the recorded draft; Fact inside a longer number).
- [ ] 5.2 GREEN `eval/policy_metrics.py`, every metric a count with its total.
- [ ] 5.3 RED then GREEN `tests/unit/evaluation/test_policy_runner.py`, `eval/policy_runner.py`: replay without credentials; PE "One run publishes both evaluations" (Question that needs no recording); a missing or stale recording names the question id and never calls.
- [ ] 5.4 RED `tests/unit/evaluation/test_policy_table.py`: PE "Results as counts" (Count with its total, "12 de 14"); PE "Cost and latency per question" (Question without a call: 19 calls, from the recordings); header with model, prompt version, date, questions, clauses and calls; lexical BM25 with the passage count, never "semántica" or "vectorial".
- [ ] 5.5 GREEN `eval/policy_table.py`; make the cost and latency functions of `eval/metrics.py` public and reuse them.
- [ ] 5.6 RED `tests/unit/evaluation/test_policy_publish.py`: PE "One run publishes both evaluations" (Repeated run, with receipt tables identical to v0.1.0; Missing policy recording); a damaged policy file gives `error: ValidationError` and no change; PE "Results only from paid calls" (Fake response; One call for two recordings); PE "Check mode" (Unused policy recording; Trial recordings present; Check changed without a new recording; writes nothing).
- [ ] 5.7 Make the `data` fixture of `tests/unit/evaluation/test_table.py` also copy `policy/`; no receipt assertion changes (design "Testing Strategy").
- [ ] 5.8 GREEN `eval/publish.py` (both evaluations; one paid-call pass, receipts then questions; section appended after the receipt tables inside the same markers; `render_table` and `replace_table` untouched) and the run message in `eval/__main__.py` (D12).
- [ ] 5.9 TRIANGULATE `tests/unit/evaluation/test_policy_publish.py`: trial calls left in the ledger are not an error; CRLF line endings pass `--check`; text outside the markers is kept (PE "Results only from paid calls").
- [ ] 5.10 RED `tests/unit/evaluation/test_readme_statements.py`: the trial-call number in `README.md` (read-only) equals the ledger calls after the 33 of v0.1.0 minus the published recordings; the count 33 and the time of call 33 are pinned, and later calls are later ("README statements").
- [ ] 5.11 GREEN `README.md`, in Spanish next to the policy results, per PE "Stated method and limits" (Retriever adjusted after measuring; No adjustment) and PQ "Limits of the checks": lexical BM25, never semantic or vector search; a policy this size would fit in the prompt, so retrieval demonstrates the method; the policy is fictitious; one author wrote policy, questions and prompt; trial calls and published paid runs; each adjustment made after measuring, or none; a real quote may not support its answer, only required facts and accepted clauses reveal it, and numbers in words are not checked. Update "Estado", "Cómo reproducirlo" and "Siguientes pasos".
- [ ] 5.12 Run `uv run python -m eval run` to write the block in `README.md`, then `uv run python -m eval run --check`. `.github/workflows/ci.yml` (read-only) already runs the check without credentials (PE "Check mode").
- [ ] 5.13 Update `AGENTS.md`: the one idea and Flow step 6 (three outcomes); architecture table (remove the FAISS row; add BM25 retrieval with Spanish stemming, in memory; the Anthropic API also answers policy questions; no embeddings); ports sentence; layout without the faiss adapter; evaluation (20 questions, 6 without an answer); Milestone 2 as lexical retrieval with citations.
- [ ] 5.14 Update the commands table of `AGENTS.md`: both `eval run` rows replay both evaluations; add `eval record --live --target policy-trials` and `--target policy` (both run in R4b), marked as paid and approval-gated.
- [ ] 5.15 Update `openspec/config.yaml`: the state line, and remove "FAISS on S3" from the planned cloud.
- [ ] 5.16 REFACTOR; GATE with `eval run --check`.
- [ ] 5.17 (user) Open and merge: ask for SHIP `feat(eval): publish the policy question results`; in review, confirm the number of published paid runs, which no test can check; squash-merge.

## Release v0.2.0 (not a slice) | needs R5

- [ ] REL.1 Verify the proposal's success criteria: CI green without credentials; every answer shown has a verified citation; a test ties the policy to `CAPACITY_POLICY`; the table shows hit@5, correct answers, not answered, wrong and shown, cost and latency; Milestone 1 recordings and results unchanged; ledger total at most USD 5.
- [ ] REL.2 On the user's request, cut release/0.2.0 from develop; set version 0.2.0 in `pyproject.toml` and run `uv lock` so `uv.lock` matches; GATE with `eval run --check`; open a PR into main.
- [ ] REL.3 (user) Merge it with a **merge commit**, never squash: the v0.1.0 release was squashed by mistake and had to be repaired. Check the author email first.
- [ ] REL.4 On the user's request, tag v0.2.0 on that merge commit of main and push the tag.
- [ ] REL.5 (user) Merge main back into develop through a PR with a merge commit.

---

**CUT LINE: everything above is the presentable Milestone 2. R6 and R7 are optional, add no spec requirement and come after v0.2.0. R7 is dropped first.**

---

## Phase 6: Optional slices

These tasks trace to the R6 and R7 rows of the Rollout and File Changes tables of `design.md`.

### R6: Local embeddings beside BM25 (~200) | needs R3, R5 | feat/r6-local-embeddings

- [ ] 6.1 Choose the embedding model, its optional dependency group and the format of the committed vectors (design open question); stop and report if unusable.
- [ ] 6.2 RED `tests/unit/infrastructure/test_dense_retriever.py` and a dense entry in `tests/contract/test_passage_retriever_contract.py`: committed vectors, no network.
- [ ] 6.3 GREEN `TextEmbedder` and `VectorIndex` in `app/core/ports.py`, `app/infrastructure/dense_retriever.py`, `data/synthetic/policy/embeddings.json`, and the group in `pyproject.toml` and `uv.lock`.
- [ ] 6.4 TRIANGULATE `tests/unit/infrastructure/test_dense_retriever.py`: another question ranks another passage first; a document shorter than the limit returns no repeats.
- [ ] 6.5 Publish hit@5 beside BM25 through `eval/policy_metrics.py` and `eval/policy_table.py`; BM25 stays the retriever of the published answers, so no recording changes and no paid call is made. Add the two ports to the ports sentence of `AGENTS.md`.
- [ ] 6.6 Run `uv run python -m eval run`; REFACTOR; GATE with `eval run --check`.
- [ ] 6.7 (user) Open and merge: ask for SHIP `feat(retrieval): compare local embeddings with BM25`, review, squash-merge.

### R7: Bedrock answer writer with a stub (~90) | needs R4b | dropped first | feat/r7-bedrock-writer

- [ ] 7.1 RED `tests/unit/infrastructure/test_bedrock_answer_writer.py` (stub client) and a Bedrock entry in `tests/contract/test_answer_writer_contract.py`: same contract and complete meta (PQ "Answer contract": interchangeable writers).
- [ ] 7.2 GREEN `app/infrastructure/bedrock_answer_writer.py` and its model id in `app/settings.py`. No real call, and a Bedrock policy run still stops before any call: real answers come from the Anthropic API (PQ "Shared spending limit").
- [ ] 7.3 TRIANGULATE `tests/unit/infrastructure/test_bedrock_answer_writer.py`: a cut response and an extra field give `AnswerRejected`.
- [ ] 7.4 REFACTOR; GATE with `eval run --check`.
- [ ] 7.5 (user) Open and merge: ask for SHIP `feat(policy): add a stubbed Bedrock answer writer`, review, squash-merge.

## Coverage check

| Spec requirement | Tasks |
|---|---|
| PQ Fictitious policy document | 1.3, 1.4, 1.10, 1.11, 1.15 |
| PQ Policy consistent with the capacity rule | 1.10, 1.11 |
| PQ Lexical retrieval | 3.2 to 3.6 |
| PQ Answer contract | 2.1, 2.3, 4b.1, 4b.2, 4b.8, 7.1 |
| PQ Ordered checks | 2.1, 2.3 to 2.6 |
| PQ Three distinct outcomes | 2.2, 2.3, 2.5 |
| PQ Limits of the checks | 2.4, 5.11 |
| PQ Recorded and replayed answers | 4a.2, 4b.6 to 4b.8, 4b.15 |
| PQ Shared spending limit | 4b.4, 4b.5, 4b.9, 4b.10, 4b.12, 4b.16 |
| PQ Trial calls kept apart | 1.7, 4b.9, 4b.10, 4b.17 |
| PQ No question text in logs | 2.7, 2.8, 4b.9 |
| PE Question set | 1.6 to 1.8, 1.12 |
| PE Freeze before the paid run | 1.7, 1.12, 3.9, 4b.2, 4b.13, 4b.14 |
| PE Answer metrics | 1.5, 3.7, 5.1, 5.2 |
| PE Results as counts | 5.4, 5.5 |
| PE Cost and latency per question | 5.4, 5.5 |
| PE One run publishes both evaluations | 5.3, 5.6, 5.8 |
| PE Results only from paid calls | 5.6, 5.8, 5.9 |
| PE Check mode | 5.6, 5.8, 5.12 |
| PE Stated method and limits | 3.10, 5.4, 5.10, 5.11 |

**Requirements with no task: none** (20 requirements, 46 scenarios). GATE, SHIP, merge and release tasks trace to the Conventions section of `AGENTS.md`.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | Production code: ~1,455 to the cut line (6 PRs); ~1,745 with R6 and R7 (8 PRs). Tests, data files, recordings, ledger and `uv.lock` not counted; design estimates, not measurements |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | One PR per slice into develop: R1, R2, R3, R4a, R4b, R5, then R6, R7 (R4a may go at any point before R4b) |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

The risk is High for the change as a whole. No single slice forecasts above 400 production lines; R4b (~340) and R5 (~310) are the closest.

**Chain decision, open for the orchestrator.** Gitflow and the proposal already fix one `feat/*` PR per slice into `develop`. What is not chosen is whether a dependent slice may start on its unmerged parent branch and be rebased after the squash (recommended: `stacked-to-main`, with `develop` as the trunk) or waits for the merge. A feature-branch chain would add a tracker over `develop` with no benefit, and no slice needs a size exception. Also needed before apply: the user's go-ahead for commits and pushes.

### Suggested Work Units

One PR per unit. Focused tests run as `uv run pytest <paths> --no-cov`; the coverage gate applies to the full run. Per-slice risk: High from 350 lines, Medium from 300, else Low.

| Unit | Lines, risk | Focused test paths | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| R1 policy, questions | ~220, Low | `tests/unit/core/test_evidence.py tests/unit/core/test_policy_document.py tests/unit/evaluation/test_policy_facts.py tests/unit/evaluation/test_policy_questions.py tests/integration/test_policy_consistency.py` | N/A: no driver yet | policy data, parser, validation, evidence move |
| R2 checks, use case | ~250, Low | `tests/unit/core/test_citation_check.py tests/unit/core/test_answer_question.py tests/unit/test_log_redaction.py` | N/A: fakes only | answer types, checks, use case, ports |
| R3 retrieval | ~160, Low | `tests/unit/infrastructure/test_bm25_retriever.py tests/contract/test_passage_retriever_contract.py tests/unit/evaluation/test_policy_metrics.py tests/integration/test_policy_retrieval.py` | hit@5 over the committed files, no model call | retriever, setting, dependency |
| R4a shared pieces | ~175, Low | `tests/unit/infrastructure/test_jsonl_store.py tests/unit/infrastructure/test_anthropic_call.py tests/unit/infrastructure/test_anthropic_extractor.py tests/unit/infrastructure/test_replay_extractor.py` | `eval run --check` on the committed recordings | two new and two refactored modules; revert if a Milestone 1 result changes |
| R4b writer, paid runs | ~340, Medium | `tests/unit/infrastructure tests/contract/test_answer_writer_contract.py tests/unit/evaluation/test_record_command.py tests/integration/test_policy_replay.py` | Unapproved run stops; two approved `eval record` runs | schema, writers, command, recordings; keep the ledger |
| R5 results | ~310, Medium | `tests/unit/evaluation` | `eval run`, then `eval run --check` | runner, table, publisher, README block |
| R6 embeddings | ~200, Low | `tests/unit/infrastructure/test_dense_retriever.py tests/contract/test_passage_retriever_contract.py` | hit@5 beside BM25, no paid call | dense retriever, two ports, vectors |
| R7 Bedrock writer | ~90, Low | `tests/unit/infrastructure/test_bedrock_answer_writer.py tests/contract/test_answer_writer_contract.py` | Stub client only | one adapter and its setting |
