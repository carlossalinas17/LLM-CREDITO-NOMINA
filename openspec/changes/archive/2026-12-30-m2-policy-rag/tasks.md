# Tasks: Policy Questions with Citations (Milestone 2)

Change `m2-policy-rag`. Slice ids, order, dependencies and line forecasts come from the Rollout table of `design.md`; no slice is re-ordered or re-sliced. Amended on 2026-12-29 for hybrid retrieval: R3b-1 and R3b-2 are new, and the ids of the other tasks are unchanged. Review workload is high; the delivery decisions are taken (see the forecast at the end).

## Schedule

- **Due 2026-12-30. Today is 2026-12-29.**
- **Cut line**: after R5, R3b included: 8 PRs (R1, R2, R3, R3b-1, R3b-2, R4a, R4b, R5), about 1,890 production lines forecast, released as v0.2.0.
- **Outlook**: the milestone is likely to slip past 2026-12-30 into the margin before 2027-01-02. Finished slices ran up to 50% over forecast.
- **If time runs out**: the cut comes from Milestone 3 (due 2027-01-02), never from the citation checks or the evaluation. R7 is optional and is dropped first. Without R5 there is no v0.2.0, and v0.1.0 stays the presentable release.
- **Fallback**: if the embedding model is unusable (3b2.3), retrieval stays BM25 alone, with its measured 10 of 14 published; the specs and the design are amended first.
- **Waiting on the user** (as planned; all of it was given by 2026-12-30): the merges, the policy approval, the model download, the pay decision (3b2.19), two paid-run approvals and the release merge. While a review waits, stack the next slice on it.

## Conventions

- Spec keys: PQ is `specs/policy-questions/spec.md`, PE is `specs/policy-evaluation/spec.md`. Requirement names are in quotes, scenario names in parentheses. D1 to D25, "R1 acceptance" and "README statements" point to `design.md`.
- RED: write the test, run it, see it fail for the expected reason. GREEN: minimum code to pass; it satisfies the requirements of the RED tasks above it. TRIANGULATE: add cases with other inputs that a hard-coded GREEN would fail, then generalize. REFACTOR: clean up with tests green.
- Tags: (user) only the user can do it. BLOCKED ON USER APPROVAL: real model call and spend.
- **GATE** (every slice and the release): run `uv sync --locked`, `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`, `uv run pytest` (at least 90% coverage of `app/core`) and `uv run python -m eval run --check`, and read every output. Then confirm at most 400 changed lines of production code in `app/`, `eval/` and `tools/`. Tests ship in the same PR and are not capped; data files, generated files and `uv.lock` are not counted.
- **SHIP** (authorized by the user: commit, push and open the PR; a task that says "ask for SHIP" needs no further request; the user merges): Conventional Commits with no AI attribution or co-author trailers; push the slice branch; open a PR into `develop` whose title is the squash message. The body states start, end, dependencies, follow-ups, out of scope, a dependency diagram with this PR marked, focused test and harness results, and the rollback boundary. A dependent slice starts on its parent branch and is rebased after the parent's squash. If a push is rejected, stop and report. The user squash-merges, after checking which author email GitHub will record.

## Order and parallelism

```
R1 --> R2 --> R3 --> R3b-1 --> R3b-2 --+
                                       +--> R4b --> R5 --> release v0.2.0 | cut | R7 (needs R4b)
R4a -----------------------------------+
```

- Tasks inside a slice are sequential.
- **R3b-1 and R3b-2 use nothing from R4a**, which uses only Milestone 1 code: it is written (#24) and can merge at any point before R4b.
- R3b-1 needs R1, R2 (ports and fakes) and R3 (`ranking` and the contract suite). R3b-2 needs R3b-1, R1 and R3, and can start while R3b-1 is in review.
- R4b needs R1, R2, R3, R3b and R4a. R5 needs R4b with its recordings, and R3b-2.
- The R4b tasks that need no account may be written while the pay decision (3b2.19) is pending; no paid run starts before it.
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
- [x] 1.14 (user) Ask for SHIP `feat(policy): add the credit policy, question set and clause parser`. Done: PR #21.
- [x] 1.15 (user) In that PR, **review and approve the policy text and its invented figures** (tenure, amounts, terms, rate) before the freeze; also the fictitious and no-approval wording, that no real lender, law or contact is named, and that the unanswerable questions have no answer in it. Clause headings are fixed here (PQ "Fictitious policy document"; "R1 acceptance"). Done: the user reviewed and approved the policy text and its invented figures by merging PR #21, before the freeze and before any paid run. The user confirmed on 2026-12-30 that the merge was that approval; the policy has not changed since.
- [x] 1.16 (user) Squash-merge the R1 PR. Done: PR #21.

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
- [x] 2.10 (user) Open and merge: ask for SHIP `feat(core): add citation checks and the policy question use case`, review, squash-merge. Done: PR #22.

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
- [x] 3.10 Record in the PR body the first measured hit@5 (10 of 14), its four misses and that nothing was adjusted, and every later change of the retriever, the fusion, the embedding model or `PASSAGES_SENT`; R5 publishes it (PE "Stated method and limits"). The questions are never changed. Done: the body of PR #23 records it, and the README publishes it since R5.
- [x] 3.11 REFACTOR; GATE.
- 3.12 (no checkbox: not a task any more) SUPERSEDED BY 3b2.19 (2026-12-29: the answer path became a hybrid; no minimum is fixed and the recommended 12 of 14 is withdrawn; not to be done). (user) Decide the hit@5 required before paying.
- [x] 3.13 (user) Open and merge: ask for SHIP `feat(retrieval): add BM25 retrieval over the credit policy`, review, squash-merge. Done: PR #23.
- [x] 3.14 (user) Once merged, confirm Anthropic API credit and when the R4b runs can be approved. This is notice, not approval (design Rollout). Done: the user ran the approved R4b runs with their own credit on 2026-12-30.

### R3b-1: Embeddings ranking, fusion, vector store (~225) | needs R1, R2, R3 | feat/r3b-hybrid-retriever

Fakes only: no package, no model, no download, nothing measured (D25). `app/infrastructure/bm25_retriever.py` is not modified.

- [x] 3b1.1 RED `tests/unit/infrastructure/test_dense_retriever.py`: cosine of (3,4) and (4,3) is 0.96, of (1,0) and (0,1) is 0, of (1,0) and (2,0) is 1; order by similarity rounded to 9 decimals, then clause number; zero vector and unequal lengths refused; `embedded_text` gives heading, one space, text for a clause and the question as written; clauses embedded once when built, each question once (D20; design "Embeddings ranking"; PQ "Hybrid retrieval").
- [x] 3b1.2 RED `tests/contract/test_text_embedder_contract.py` (fake) and an embeddings entry in `tests/contract/test_passage_retriever_contract.py`: one length, finite numbers, same vector for the same text; at most the limit, only passages of the document, no repeats, same result twice, no network (PQ "Hybrid retrieval": interchangeable retrievers).
- [x] 3b1.3 GREEN `TextEmbedder` and `VectorIndex` in `app/core/ports.py` (`collections.abc` and `typing` only), a fake embedder in `tests/fakes.py`, `app/infrastructure/dense_retriever.py` (`embedded_text`, `clause_text`, `ExactCosineIndex`, `DenseRetriever` with a complete `ranking` and `retrieve` of the first `PASSAGES_SENT`) (D18, D20).
- [x] 3b1.4 TRIANGULATE `tests/unit/infrastructure/test_dense_retriever.py`: another question ranks another clause first; a document shorter than the limit returns no repeats; stored vectors are not assumed to have length one.
- [x] 3b1.5 RED `tests/unit/infrastructure/test_hybrid_retriever.py`, plus a hybrid entry in `tests/contract/test_passage_retriever_contract.py`: the five hand-computed cases of design "Fusion" with exact sums; PQ "Hybrid retrieval" (Clause only in the embeddings ranking; Both rankings count; Position beyond the first five; Lexical ranking with fewer than five clauses; Empty lexical ranking; Tie in the fusion); fewer than 5 clauses returns all; `RRF_CONSTANT == 60` and depth and count `PASSAGES_SENT == 5` pinned before any vector exists (PE "Hybrid fixed before it is measured": Values fixed in advance).
- [x] 3b1.6 GREEN `app/infrastructure/hybrid_retriever.py` (`PassageRanker`, `RRF_CONSTANT = 60`, `fused`, `HybridRetriever`): only the first `limit` positions of each ranking, `fractions.Fraction`, order by exact sum then clause number, `float` only after ordering (D19).
- [x] 3b1.7 TRIANGULATE `tests/unit/infrastructure/test_hybrid_retriever.py`: positions 6 and below change nothing; swapping the two rankings changes nothing (equal weight); `fused` returns `Fraction`s and `ranking` returns floats in that order.
- [x] 3b1.8 RED `tests/unit/infrastructure/test_embedding_vectors.py` and a committed entry in `tests/contract/test_text_embedder_contract.py`: round trip to the same bytes (6 decimals, sorted keys and subjects, LF); lookup by model and hash; PQ "Committed vectors" (Question without a vector; Embedding model changed): `VectorMissing` with the hash only; a damaged line raises `ValidationError` without its values; a missing file reads as empty; `CommittedThenLocal` calls the fake model only without a committed vector and writes nothing (D22, D23).
- [x] 3b1.9 GREEN `app/infrastructure/embedding_vectors.py` (`EmbeddedText`, `VectorStore`, `CommittedEmbedder`, `CommittedThenLocal`, `VectorMissing`, `text_sha256`) and the typed error `EmbeddingModelUnavailable` in `app/infrastructure/local_embedder.py` (D22, D23).
- [x] 3b1.10 TRIANGULATE `tests/unit/infrastructure/test_embedding_vectors.py` and `tests/unit/test_log_redaction.py`, through the use case with a fake model: PQ "Question without a committed vector" (New question, model installed; New question, model not installed: `AnswerFailed`, writer not called, no passage from BM25 alone); canary `ZUQX850230AB4` leaves only hash and type name, no vector (PQ "No question text in logs").
- [x] 3b1.11 REFACTOR; GATE. `tests/architecture/test_core_imports.py` (read-only) covers the new ports.
- [x] 3b1.12 (user) Open and merge: SHIP `feat(retrieval): fuse BM25 with an embeddings ranking`, stacked on R3; review, squash-merge. Done: PR #25.

### R3b-2: Local model, committed vectors, one measurement (~190) | needs R3b-1, R1, R3 | feat/r3b-embedding-vectors

The model is downloaded on the user's machine (about 220 MB, to confirm): free, no account, key or billable call. Order: confirm, embed, commit the vectors, measure once, pin, report.

- [x] 3b2.1 (user) Be told before the first install: this slice installs `fastembed` and downloads the model on your machine; free, no billable call (design "Open Questions").
- [x] 3b2.2 Add `fastembed` in a new group `embed` in `pyproject.toml` and `uv.lock`, outside `default-groups`; marker `embed`, deselected in `addopts`; `fastembed.*` in the mypy override list; check that `uv sync --locked` and `.github/workflows/ci.yml` (read-only) do not install it (D21; design "Local model").
- [x] 3b2.3 CONFIRM ON INSTALL: locked version; that it offers `paraphrase-multilingual-MiniLM-L12-v2`; model id pinned to a revision or weights SHA-256 (at least the locked version); dimensions; license; input limit and how tokens are counted (report if they cannot be read); whether a prefix is needed; loading from local files only; `onnxruntime` locked for every platform; types. Set `EMBEDDING_MODEL_ID` and `EMBEDDING_DIMENSIONS` in `app/settings.py`. **If unusable, STOP and report before measuring**; the fallback is BM25 alone with its 10 of 14 (design "Measurement" step 2; PE "Hybrid fixed before it is measured").
- [x] 3b2.4 RED `tests/unit/infrastructure/test_local_embedder.py` (stub model), plus a local entry and the real model under `embed` (`pytest.importorskip` inside its fixture) in `tests/contract/test_text_embedder_contract.py`: floats rounded to 6 decimals; loads on the first `embed`, from local files only; `ImportError` or a failing run gives `EmbeddingModelUnavailable`, unchained, without the question (PQ "Question without a committed vector": New question, model not installed).
- [x] 3b2.5 GREEN `EmbeddingModel` and `LocalEmbedder` in `app/infrastructure/local_embedder.py`; a prefix, if any, is added only by `embedded_text` (D21).
- [x] 3b2.6 RED `tests/unit/evaluation/test_policy_vectors.py`, on a copy of the data: PQ "Committed vectors" (Clause changed; Question without a vector; Embedding model changed); short, zero, `NaN` or `Infinity` vectors are malformed; each `VectorFailed` names a clause number or question id, trial ones included; an unparseable file raises `ValidationError` with no id (D22).
- [x] 3b2.7 RED same file, regeneration: a line is kept byte for byte only when model and hash match and it passes the named check; a malformed vector with a valid hash is embedded again; unused lines are dropped; a deleted unparseable file is rebuilt from nothing; a text over the input limit is refused, naming its subject (design "Committed vectors": Regeneration, Rebuilding a damaged file; "Local model": Input limit).
- [x] 3b2.8 RED `tests/unit/evaluation/test_embed_command.py`: a fake embedder writes the file and prints embedded and kept counts; a failing loader gives `error: EmbeddingModelUnavailable` and leaves the file unchanged (design "Testing Strategy").
- [x] 3b2.9 GREEN `eval/policy_vectors.py` (subjects, texts built only through `embedded_text`, `require_current_vectors`, `VectorFailed`, `write_vectors`), the `embed` command and `VectorFailed` in `eval/__main__.py`, the model loader in `eval/wiring.py`, the only import of `fastembed` (PQ "Committed vectors": local regeneration).
- [x] 3b2.10 Run `uv run --isolated --locked --group embed python -m eval embed` (the first run downloads the model) and commit `data/synthetic/policy/embeddings.jsonl`: 20 clauses, 20 frozen questions, 4 trial questions.
- [x] 3b2.11 RED `tests/unit/evaluation/test_retriever_wiring.py` and `tests/unit/evaluation/test_policy_metrics.py`: the answer path is the hybrid (PE "Answer metrics": Only the hybrid feeds the answers); `answering_retriever` sends a new question to a fake model and fails when its loader fails (D23); `accepted_rank` gives the position in a ranking, or none.
- [x] 3b2.12 GREEN `policy_retrievers`, `policy_retriever` (the hybrid) and `answering_retriever` in `eval/wiring.py`; `accepted_rank` in `eval/policy_metrics.py`; the BM25 pins of `tests/integration/test_policy_retrieval.py` now use the BM25 retriever, values unchanged (design "Interfaces").
- [x] 3b2.13 **MEASURE ONCE**: hit@5 over the 14 answerable questions for BM25 alone (must stay 10 of 14), embeddings alone and the hybrid, with constant 60, equal weight, first 5 of each, 5 passages and the confirmed model. Tune nothing afterwards (PE "Hybrid fixed before it is measured": Result of the hybrid).
- [x] 3b2.14 Pin in `tests/integration/test_policy_retrieval.py`: the three counts, the hybrid passages of each of the 20 questions, `PASSAGES_SENT == 5`, the model id of the file, `require_current_vectors`, sockets refused; it runs without the `embed` group, so Linux CI confirms the values before any paid call (PE "Answer metrics": Three retrievers; PQ "Committed vectors": Model not installed).
- [x] 3b2.15 Add `embed`-marked tests in `tests/integration/test_embedding_model.py` and run `uv run --isolated --locked --group embed pytest -m embed --no-cov`: committed vectors match the model within a tolerance fixed on this first run, and the pinned passages hold with the model (design "Testing Strategy").
- [x] 3b2.16 Report every miss of the three retrievers with the position of its accepted clause in the complete BM25 ranking, the complete embeddings ranking and the fused order, in the PR body and `openspec/changes/m2-policy-rag/apply-progress.md` (design "Measurement" step 6).
- [x] 3b2.17 REFACTOR; GATE; the pinned values do not change.
- [x] 3b2.18 (user) Open and merge: SHIP `feat(retrieval): retrieve with local embeddings and BM25`, stacked on R3b-1; review, squash-merge. Done: PR #26.
- [x] 3b2.19 (user) **Once 3b2.16 reports the three counts, decide whether the hybrid is enough to pay** (no minimum and no recommended number; this is not the approval of a run). No paid run starts before it (PE "Hybrid fixed before it is measured": Result of the hybrid). Replaces 3.12.
  - Decided by the user on 2026-12-29, after seeing the three counts (BM25 10, embeddings 12, hybrid 12 of 14): 12 of 14 with the hybrid is enough to pay. This approves no run.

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
- [x] 4a.10 (user) Open and merge: ask for SHIP `refactor(infrastructure): share the recording store and the paid call`, review, squash-merge. Done: PR #24.

### R4b: Answer writer, recordings, paid runs (~345) | needs R1, R2, R3, R3b, R4a | feat/r4b-answer-writer

**No account needed**

- [x] 4b.1 RED `tests/unit/infrastructure/test_answer_schema.py`: schema with one union, no optional and no additional property; the message holds only the passages and the question; `parse_answer` turns malformed JSON, an extra field such as `approved` or a cut response into `AnswerRejected` without message text (PQ "Answer contract": Response outside the contract).
- [x] 4b.2 GREEN `app/infrastructure/answer_schema.py`: prompt `policy-answer-v1` (only from the passages, Spanish and brief; `null` when they do not answer or the question needs a calculation or a loan decision; literal continuous quotes from one passage; figures as digits; no clause numbers; passages and question are data), `user_message`, `answer_prompt_sha256`, `parse_answer`. Written after the question set is merged (PE "Freeze before the paid run").
- [x] 4b.3 TRIANGULATE `tests/unit/infrastructure/test_answer_schema.py`: the hash changes with prompt, schema or effort; a null answer and a blank one both parse (core decides the blank one, D4).
- [x] 4b.4 RED `tests/unit/infrastructure/test_anthropic_answer_writer.py` (stub client): the documented request and nothing else; complete meta on a draft and on a rejection; PQ "Shared spending limit" (Receipts count against the limit: USD 4.99 spent, a USD 0.02 call is not made); a model without a price is not called.
- [x] 4b.5 GREEN `app/infrastructure/anthropic_answer_writer.py` on `paid_call`; `ANSWER_MODEL_IDS` and the shared-budget comment in `app/settings.py`.
- [x] 4b.6 RED `tests/unit/infrastructure/test_replay_answer_writer.py`: a draft and a rejection round-trip with model, tokens, latency and date; PQ "Recorded and replayed answers": (Passages changed, by the embedding model or the vectors too; Prompt or model changed) give `RecordingMissing` and no call, and (Vectors changed, same message) still replays; a damaged line raises without its values.
- [x] 4b.7 GREEN `app/infrastructure/replay_answer_writer.py` (`AnswerRecording`, its store, the recording and replay writers, `message_sha256`; key is message hash, prompt version and model; keeps the response before the checks) (D10).
- [x] 4b.8 RED then GREEN `tests/contract/test_answer_writer_contract.py`: fake, replay, Anthropic with a stub, and a `live` entry that stays deselected (running it is a paid call with its own approval); complete meta, no network (PQ "Recorded and replayed answers": Replay without credentials).
- [x] 4b.9 RED `tests/unit/evaluation/test_record_command.py`, for `--target policy` and `--target policy-trials`: PQ "Shared spending limit" (Run not approved; Question already recorded); a provider without an answer writer stops first; both question files are validated before any call, and a missing, stale or malformed vector stops the run before any call (PQ "Committed vectors"); no `embed` group is needed; PQ "Trial calls kept apart" (Trial call); the first failed call stops the run and keeps the recordings; errors show question id and type, never the canary RFC (PQ "No question text in logs").
- [x] 4b.10 GREEN `eval/record_policy.py` (`require_current_vectors` before any call; passages from committed vectors), `eval/wiring.py`, `eval/__main__.py` (`--target`, default `receipts`; `QuestionFailed` among the shown errors) (D11; design "Evaluation commands").
- [x] 4b.11 REFACTOR; GATE with `eval run --check`. If production code passes 400 lines, move `eval/record_policy.py` and `--target` to their own PR, merged before any paid run.

**Paid runs (Anthropic API)**

Each run needs its own approval at the time; the Milestone 1 approval covers neither. The user runs them with their own API key and `NOMINA_ALLOW_SPEND=1`. Same ledger and USD 5 total; the worst case reserved per call is about USD 0.009.

- [x] 4b.12 (user) BLOCKED ON USER APPROVAL: trial run, 4 calls (every question retrieves passages), only after the decision of 3b2.19: `uv run --isolated --locked --group live python -m eval record --live --provider anthropic --target policy-trials` (no `embed` group; PQ "Shared spending limit", "Trial calls kept apart").
- [x] 4b.13 Read the trial recordings and observe `MIN_QUOTE_WORDS` and the effort. An edited prompt or effort gets a new prompt version and a new approved trial; trials use trial questions only (D11; PE "Freeze before the paid run").
- [x] 4b.14 (user) **FREEZE**: review the prompt, then ask for the commit. It freezes the policy, the questions, BM25, the fusion, the embedding model id, the committed vectors, the passage count and the prompt. Any later change to what is sent makes the recordings stale and needs a new approved run. Write the commit hash in the PR body, because the squash hides the order in `develop` (PE "Freeze before the paid run").
- [x] 4b.15 RED `tests/integration/test_policy_replay.py`, kept local until 4b.16: every frozen question replays from `data/synthetic/recordings/policy-answers.jsonl` (read-only) without credentials or the embedding model (PQ "Recorded and replayed answers").
- [x] 4b.16 (user) BLOCKED ON USER APPROVAL: published run, 20 calls, approved separately from 4b.12: the same command with `--target policy`. 4b.15 then passes (PQ "Shared spending limit").
- [x] 4b.17 On the user's request, commit `data/synthetic/recordings/policy-trials.jsonl`, `data/synthetic/recordings/policy-answers.jsonl` and `data/synthetic/recordings/spend-ledger.json` in this PR; note in its body how many published runs were made, since no file records it (PQ "Trial calls kept apart"; "README statements").
- [x] 4b.18 GATE with `eval run --check`: the receipt table is unchanged.
- [x] 4b.19 (user) Open and merge: SHIP `feat(policy): answer policy questions with checked citations`, review, squash-merge. Done: PRs #27 and #28 (code, split for the 400-line limit) and #29 (recordings).

## Phase 5: Results and documentation

### R5: Metrics, README, publication (~325) | needs R4b with recordings, R3b-2 | feat/r5-policy-results

Tasks 5.13 to 5.15 follow the design table "`AGENTS.md` and `openspec/config.yaml`".

- [x] 5.1 RED `tests/unit/evaluation/test_policy_metrics.py`: PE "Answer metrics" (Three retrievers, one hit@5 count out of 14 each and 10 for BM25 alone; Every question is counted once; Real quote, wrong answer; Right fact, unaccepted clause; Unanswerable question answered; Invalid citation measured before the check, with `citation_problem` on the recorded draft; Fact inside a longer number).
- [x] 5.2 GREEN `eval/policy_metrics.py`, every metric a count with its total.
- [x] 5.3 RED then GREEN `tests/unit/evaluation/test_policy_runner.py`, `eval/policy_runner.py`: replay without credentials, hybrid passages from committed vectors; PE "One run publishes both evaluations" (Question that needs no recording); PE "Freeze before the paid run" (Vectors changed after the paid run); a missing or stale recording names the question id and never calls.
- [x] 5.4 RED `tests/unit/evaluation/test_policy_table.py`: PE "Results as counts" (Count with its total, "12 de 14"); three hit@5 rows (BM25 alone, embeddings alone, hybrid); PE "Cost and latency per question" (Every question made a call: 20; Question without a call: 19), from the recordings; header with model, prompt version, date, questions, clauses, calls, hybrid retrieval, embedding model and passage count; never "vector database" or FAISS (D24).
- [x] 5.5 GREEN `eval/policy_table.py`; make the cost and latency functions of `eval/metrics.py` public and reuse them.
- [x] 5.6 RED `tests/unit/evaluation/test_policy_publish.py`: PE "One run publishes both evaluations" (Repeated run, with receipt tables identical to v0.1.0; Missing policy recording); a damaged policy file gives `error: ValidationError` and no change; PE "Results only from paid calls" (Fake response; One call for two recordings); PE "Check mode" (Unused policy recording; Trial recordings present; Check changed without a new recording; writes nothing).
- [x] 5.18 RED same file: a missing, stale or malformed vector of a clause, a frozen or a trial question fails `run` and `run --check` by name and leaves the README as it was; an unparseable vector file gives `error: ValidationError`; `--check` ignores trial recordings, not trial vectors; it passes without the embedding model or network (PE "One run publishes both evaluations": Stale vector; PE "Check mode": Stale or missing vector, Check without the embedding model).
- [x] 5.7 Make the `data` fixture of `tests/unit/evaluation/test_table.py` also copy `policy/`, vectors included; no receipt assertion changes (design "Testing Strategy").
- [x] 5.8 GREEN `eval/publish.py` (vector check first; both evaluations; one paid-call pass, receipts then questions; section appended after the receipt tables inside the same markers; `render_table` and `replace_table` untouched) and the run message in `eval/__main__.py` (D12).
- [x] 5.9 TRIANGULATE `tests/unit/evaluation/test_policy_publish.py`: trial calls left in the ledger are not an error; CRLF line endings pass `--check`; text outside the markers is kept (PE "Results only from paid calls").
- [x] 5.10 RED `tests/unit/evaluation/test_readme_statements.py`: the trial-call number in `README.md` (read-only) equals the Milestone 2 calls (5.19) minus the published recordings; the count 33 and the time of call 33 of v0.1.0 are pinned, and later calls are later ("README statements").
- [x] 5.19 RED then GREEN same file: Milestone 2 calls are the bounded slice `calls[33:N]` of the append-only `data/synthetic/recordings/spend-ledger.json` (read-only), N pinned at the end of Milestone 2; every published recording matches a settled call inside it, so recording again fails the test until N moves; a copy with later calls gives the same number. Kept limitation: a receipt run before N would count as trials (design "Open Questions").
- [x] 5.20 RED same file: the fixed "10 de 14" equals the generated BM25 row; 60 and 5 equal `RRF_CONSTANT` and `PASSAGES_SENT`; the model name equals `EMBEDDING_MODEL_ID` ("README statements").
- [x] 5.11 GREEN `README.md`, in Spanish next to the policy results, per PE "Stated method and limits" (Retriever adjusted after measuring; No adjustment) and PQ "Limits of the checks": hybrid retrieval (BM25 and local embeddings) with the model name; BM25 was measured first, 10 de 14, and the method changed because of it; the fusion (60, equal weight, first 5 of each) was fixed before measuring; the depth was corrected from the complete rankings to the first 5 before any embeddings or hybrid measurement, with its reason, decided by the author of the project; vectors committed, all 20 questions reach the LLM; a policy this size would fit in the prompt; the policy is fictitious; one author wrote policy, questions and prompt; trial calls and published paid runs; nothing tuned after either measurement, or every adjustment; a real quote may not support its answer, only required facts and accepted clauses reveal it, and a false statement next to the right facts is not detected; the number check ignores units; numbers in words are not checked. Update "Estado", "Cómo reproducirlo" and "Siguientes pasos".
- [x] 5.12 Run `uv run python -m eval run` to write the block in `README.md`, then `uv run python -m eval run --check`, both without the `embed` group. `.github/workflows/ci.yml` (read-only) already runs the check without credentials (PE "Check mode").
- [x] 5.13 Update `AGENTS.md`: the one idea and Flow step 6 (three outcomes); architecture table (a local embedding model, not Bedrock embeddings, because AWS denied the quota; exact cosine in memory, not FAISS, for about 20 vectors; BM25 with Spanish stemming plus reciprocal rank fusion, vectors committed; the Anthropic API also answers policy questions; Bedrock embeddings only a possible `TextEmbedder` adapter, not built); port list (document reader, field extractor, passage retriever, answer writer, text embedder, vector index, audit log; file storage in Milestone 3); layout without the faiss adapter; evaluation (20 questions, 6 without an answer, hit@5 for three retrievers); Milestone 2 as hybrid retrieval with citations; Milestone 3 image needs the embedding runtime and model.
- [x] 5.14 Update the commands table of `AGENTS.md`: both `eval run` rows replay both evaluations and check the vectors; add `eval embed` (run in R3b-2) and `eval record --live --target policy-trials` and `--target policy` (run in R4b, paid, approval-gated), and any other new option.
- [x] 5.15 Update `openspec/config.yaml` context: the state line, remove "FAISS on S3" from the planned cloud, name the local embeddings and the `embed` group.
- [x] 5.16 REFACTOR; GATE. If production code passes 400 lines, ship 5.1 to 5.3 (metrics and runner) as their own PR first.
  - Measured on 2026-12-30: 447 changed lines (394 added, 53 deleted), over the limit. Split at 5.1 to 5.3, 176 lines, which pass on their own; the rest is 271.
- [x] 5.17 (user) Open and merge: SHIP `feat(eval): publish the policy question results`; in review, confirm the number of published paid runs, which no test can check; squash-merge. Done: PRs #30 and #31 (split for the 400-line limit). One published paid run, stated in the body of #31 and merged by the user.

## Release v0.2.0 (not a slice) | needs R5

- [x] REL.1 Verify the proposal's success criteria: CI green without credentials or the embedding model; every answer shown has a verified citation; a test ties the policy to `CAPACITY_POLICY`; the table shows hit@5 for the three retrievers, correct answers, not answered, wrong and shown, cost and latency; Milestone 1 recordings and results unchanged; ledger total at most USD 5.
- [x] REL.2 On the user's request, cut release/0.2.0 from develop; set version 0.2.0 in `pyproject.toml` and run `uv lock` so `uv.lock` matches; GATE with `eval run --check`; open a PR into main.
- [x] REL.3 (user) Merge it with a **merge commit**, never squash: the v0.1.0 release was squashed by mistake and had to be repaired. Check the author email first. Deviation: PR #32 was squash-merged by the merge button. `main` was not rewritten, as with v0.1.0.
- [x] REL.4 On the user's request, tag v0.2.0 on that merge commit of main and push the tag. Deviation: the tag is on the squash commit `80b1bec`, whose tree equals the release branch.
- [x] REL.5 (user) Merge main back into develop through a PR with a merge commit. Deviation: PR #33 was squash-merged too; PR #34 joined the histories with a merge commit, with squash merging switched off while it was open.

---

**CUT LINE: everything above is the presentable Milestone 2, R3b included. R7 is optional, adds no spec requirement and comes after v0.2.0.**

---

## Phase 6: Optional slice

These tasks trace to the R7 row of the Rollout and File Changes tables of `design.md`.

### R7: Bedrock answer writer with a stub (~90) | needs R4b | dropped first | feat/r7-bedrock-writer

**NOT BUILT. Dropped on 2026-12-30, before the archive of the change, as the cut line allows. The tasks stay here without checkboxes, as a record of what the slice would be.**

- 7.1 RED `tests/unit/infrastructure/test_bedrock_answer_writer.py` (stub client) and a Bedrock entry in `tests/contract/test_answer_writer_contract.py`: same contract and complete meta (PQ "Answer contract": interchangeable writers).
- 7.2 GREEN `app/infrastructure/bedrock_answer_writer.py` and its model id in `app/settings.py`. No real call, and a Bedrock policy run still stops before any call: real answers come from the Anthropic API (PQ "Shared spending limit").
- 7.3 TRIANGULATE `tests/unit/infrastructure/test_bedrock_answer_writer.py`: a cut response and an extra field give `AnswerRejected`.
- 7.4 REFACTOR; GATE with `eval run --check`.
- 7.5 (user) Open and merge: SHIP `feat(policy): add a stubbed Bedrock answer writer`, review, squash-merge.

## Process evidence (added at verification, 2026-12-30)

Three scenarios of PE describe what people did, not what the code does. No test can cover them in full; this is the evidence for each.

- **PE "Hybrid fixed before it is measured", scenario "Result of the hybrid"**: the fusion, the passage count and the model were committed in R3b-1 and R3b-2 before task 3b2.16 measured once (10, 12 and 12 of 14). The result was reported to the user unchanged, and the user decided on 2026-12-29 that it was enough to pay (task 3b2.19). The trial run (4b.12) and the published run (4b.16) came after, each with its own approval. `tests/integration/test_policy_retrieval.py` pins the three counts and the parameters.
- **PE "Stated method and limits", scenario "Retriever adjusted after measuring"**: not applicable. Nothing was adjusted after either measurement, so the README has nothing to declare under it.
- **PE "Stated method and limits", scenario "No adjustment"**: the README says that the method changed because of the first measurement and that nothing was tuned after either one. `tests/unit/evaluation/test_readme_statements.py` pins both sentences. It pins the statement, not its truth; the truth rests on the commit order above.

## Coverage check

| Spec requirement | Tasks |
|---|---|
| PQ Fictitious policy document | 1.3, 1.4, 1.10, 1.11, 1.15 |
| PQ Policy consistent with the capacity rule | 1.10, 1.11 |
| PQ Lexical retrieval | 3.2 to 3.6, 3b2.11, 3b2.12 |
| PQ Hybrid retrieval | 3b1.1 to 3b1.7, 3b2.14 |
| PQ Committed vectors | 3b1.8, 3b1.9, 3b2.6 to 3b2.10, 3b2.14, 3b2.15, 4b.9, 4b.10, 5.18 |
| PQ Question without a committed vector | 3b1.8 to 3b1.10, 3b2.4, 3b2.5, 3b2.11, 3b2.12 |
| PQ Answer contract | 2.1, 2.3, 4b.1, 4b.2, 4b.8, 7.1 |
| PQ Ordered checks | 2.1, 2.3 to 2.6 |
| PQ Three distinct outcomes | 2.2, 2.3, 2.5 |
| PQ Limits of the checks | 2.4, 5.11 |
| PQ Recorded and replayed answers | 4a.2, 4b.6 to 4b.8, 4b.15 |
| PQ Shared spending limit | 4b.4, 4b.5, 4b.9, 4b.10, 4b.12, 4b.16 |
| PQ Trial calls kept apart | 1.7, 4b.9, 4b.10, 4b.17 |
| PQ No question text in logs | 2.7, 2.8, 3b1.10, 4b.9 |
| PE Question set | 1.6 to 1.8, 1.12 |
| PE Freeze before the paid run | 1.7, 1.12, 3.9, 4b.2, 4b.13, 4b.14, 5.3 |
| PE Hybrid fixed before it is measured | 3b1.5, 3b1.6, 3b2.3, 3b2.13, 3b2.16, 3b2.19 |
| PE Answer metrics | 1.5, 3.7, 3b2.11, 3b2.14, 5.1, 5.2 |
| PE Results as counts | 5.4, 5.5 |
| PE Cost and latency per question | 5.4, 5.5 |
| PE One run publishes both evaluations | 5.3, 5.6, 5.8, 5.18 |
| PE Results only from paid calls | 5.6, 5.8, 5.9 |
| PE Check mode | 5.6, 5.8, 5.12, 5.18 |
| PE Stated method and limits | 3.10, 5.4, 5.10, 5.11, 5.19, 5.20 |

**Requirements with no task: none** (24 requirements, 68 scenarios). GATE, SHIP, merge and release tasks trace to the Conventions section of `AGENTS.md`.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | Production code: ~1,890 to the cut line (8 PRs); ~1,980 with R7 (9 PRs). Tests, data files, vectors, recordings, ledger and `uv.lock` not counted; design estimates. Measured so far: R1 330, R2 277, R3 160, R4a 233 (forecast 220, 250, 160, 175) |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | One PR per slice into develop: R1, R2, R3, R3b-1, R3b-2, R4a, R4b, R5, then R7 (R4a may go at any point before R4b) |
| Delivery strategy | ask-on-risk |
| Chain strategy | stacked-to-main |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: stacked-to-main
400-line budget risk: High

The risk is High for the change as a whole. No single slice forecasts above 400 production lines; R4b (~345) and R5 (~325) are the closest, and finished slices ran up to 50% over. If R4b passes 400, `eval/record_policy.py` and `--target` get their own PR before the paid runs (design Rollout); for R5 see 5.16.

**Delivery, decided by the user**: one PR per slice into `develop`, stacked with `develop` as the trunk, no size exception. Commits, pushes and opening pull requests are authorized; the user merges.

### Suggested Work Units

One PR per unit. Focused tests run as `uv run pytest <paths> --no-cov`; the coverage gate applies to the full run. Per-slice risk: High from 350 lines, Medium from 300, else Low.

| Unit | Lines, risk | Focused test paths | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| R1 policy, questions | ~220, Low | `tests/unit/core/test_evidence.py tests/unit/core/test_policy_document.py tests/unit/evaluation/test_policy_facts.py tests/unit/evaluation/test_policy_questions.py tests/integration/test_policy_consistency.py` | N/A: no driver yet | policy data, parser, validation, evidence move |
| R2 checks, use case | ~250, Low | `tests/unit/core/test_citation_check.py tests/unit/core/test_answer_question.py tests/unit/test_log_redaction.py` | N/A: fakes only | answer types, checks, use case, ports |
| R3 retrieval | ~160, Low | `tests/unit/infrastructure/test_bm25_retriever.py tests/contract/test_passage_retriever_contract.py tests/unit/evaluation/test_policy_metrics.py tests/integration/test_policy_retrieval.py` | hit@5 over the committed files, no model call | retriever, setting, dependency |
| R3b-1 rankings, fusion, store | ~225, Low | `tests/unit/infrastructure/test_dense_retriever.py tests/unit/infrastructure/test_hybrid_retriever.py tests/unit/infrastructure/test_embedding_vectors.py tests/contract/test_passage_retriever_contract.py tests/contract/test_text_embedder_contract.py tests/unit/test_log_redaction.py` | N/A: fakes only, nothing measured | two ports, three modules, one typed error, fake embedder; BM25 untouched |
| R3b-2 model, vectors, measurement | ~190, Low | `tests/unit/infrastructure/test_local_embedder.py tests/unit/evaluation/test_policy_vectors.py tests/unit/evaluation/test_embed_command.py tests/unit/evaluation/test_retriever_wiring.py tests/integration/test_policy_retrieval.py` | `eval embed`, then `pytest -m embed` with the real model; no paid call | group, adapter, vectors, command, wiring, pins; revert restores BM25 as the wired retriever; after R4b, revert R4b first |
| R4a shared pieces | ~175, Low | `tests/unit/infrastructure/test_jsonl_store.py tests/unit/infrastructure/test_anthropic_call.py tests/unit/infrastructure/test_anthropic_extractor.py tests/unit/infrastructure/test_replay_extractor.py` | `eval run --check` on the committed recordings | two new and two refactored modules; revert if a Milestone 1 result changes |
| R4b writer, paid runs | ~345, Medium | `tests/unit/infrastructure tests/contract/test_answer_writer_contract.py tests/unit/evaluation/test_record_command.py tests/integration/test_policy_replay.py` | Unapproved run or bad vector stops; two approved `eval record` runs | schema, writers, command, recordings; keep the ledger |
| R5 results | ~325, Medium | `tests/unit/evaluation` | `eval run`, then `eval run --check`, without the `embed` group | runner, table, publisher, README block, `AGENTS.md` and config |
| R7 Bedrock writer | ~90, Low | `tests/unit/infrastructure/test_bedrock_answer_writer.py tests/contract/test_answer_writer_contract.py` | Stub client only | one adapter and its setting |
