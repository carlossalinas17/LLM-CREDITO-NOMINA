```yaml
schema: gentle-ai.verify-result/v1
evidence_revision: sha256:504530c214367f541d485ba3d83c58add2427f90ded7cf12d8c33b8b91248282
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
requirements: 24/24
scenarios: 68/68
test_command: uv run pytest
test_exit_code: 0
test_output_hash: sha256:6aada3daa9f6180b71ddcdfe770efb81a246751362e383d973f47daff8ecc853
build_command: uv run mypy
build_exit_code: 0
build_output_hash: sha256:8296484bb8900cedc3c7e30ef79f7db21098d64d72af92510277b6c0beb34ed1
```

## Verification Report

**Change**: m2-policy-rag (Milestone 2, released as v0.2.0)
**Verified revision**: develop `7b735c8` plus the uncommitted settlement of 2026-12-30 (`tasks.md`, `specs/policy-questions/spec.md`, `tests/unit/evaluation/test_readme_statements.py`). Production code, data and README are those of `7b735c8`; its production code is that of tag `v0.2.0`.
**Mode**: Strict TDD. Artifact store: hybrid.
**Date**: 2026-12-30

**Verdict: PASS WITH WARNINGS.** No CRITICAL finding, 1 WARNING, 5 SUGGESTION. This is the third pass. The second one checked again the items that were partial or warned, and this one the approval of the policy figures. Every command was run again in both; the rest of the matrices comes from the first pass.

How the counts are made: a requirement is COVERED when what it asks for is delivered, on any evidence. A scenario is COVERED when a test that passed in this run exercises it. Two scenarios are counted on other grounds, marked in the matrix: "Result of the hybrid" is a process step, counted on pinned tests plus recorded decisions, and "Retriever adjusted after measuring" is counted as not applicable, because its condition did not occur. `evidence_revision` is the SHA-256 of the list of SHA-256 sums of every tracked file in the worktree.

### Issues Found

**CRITICAL**: none.

**WARNING**

1. **A MUST of the spec was relaxed after the fact, without an explicit approval on record.** `specs/policy-questions/spec.md:373` said that the recordings of trial questions MUST be committed. It was amended on 2026-12-30, after the second trial run, so that those of a dropped prompt version MAY be left out. On record, as reported by the coordinator: the user asked for the removal of the four recordings, and was told about the amendment; there is no sentence of the user approving it. Nothing is hidden: the ledger has the 8 calls, and `README.md:102` counts them and says that a prompt version was dropped.

Settled since the first pass:

- The open task boxes: 124 of 124 are ticked.
- The approval of the policy figures. The user stated on 2026-12-30 that merging #21 was the approval (`tasks.md:55`). The statement was made after the paid run, but the act it describes came before: #21 (`210d179`) was merged on 2026-12-29 at 21:21 -0600, the freeze commit `f3b0314` is from 23:39, and the first paid policy call from 23:43. This rests on the word of the user, relayed by the coordinator.

**SUGGESTION**

1. No default test covers `local_files_only=not download` (`eval/wiring.py:204`); lines 196-211 are the only uncovered ones of that file. It is what enforces "MUST NOT download the model while it answers". Checked here with stub packages: the answer path passes `True`, and only `eval embed` passes `False`. A default test with the same stubs would keep it so. Known and accepted earlier.
2. `apply-progress.md` is untracked and is not in this worktree, so native status reports it as missing. Engram has the TDD tables of R1 to R4b (up to 4b.11). The one of R5 is said to be only in the untracked file, and the session summary (#1230) says that 4b.12 to 4b.18 and the release are missing from it. Decide whether it is archived with the change.
3. `PolicyMalformed` holds only a clause number and a fixed text, but it is not in `_SHOWN` (`eval/__main__.py:32-40`). With a repeated clause number, `eval run --check` prints `error: PolicyMalformed` without the number. The spec is met, because loading names it.
4. Parts of `design.md` no longer match the code. No spec is affected.
   - Line 64 says that `folded_words` is built on `folded`; both share `_unaccented` (`app/core/words.py:9-21`).
   - Line 490 gives `LocalEmbedder` one argument; it has two (`app/infrastructure/local_embedder.py:38`).
   - Line 207 names only `fastembed` in the group `embed`; `huggingface-hub` is there too (`pyproject.toml:30-33`).
   - Line 556 forecasts two paid runs; there were three, two of them trials.
   - The open questions, and the success criteria of `proposal.md`, are still unticked.
5. The evidence of some tasks (3.10 and 5.17) is the body of a pull request, which is outside the repository. A line in `tasks.md` with the fact itself would survive without GitHub.

### Completeness

| Metric | Value |
|---|---|
| Tasks with a checkbox | 124 |
| Ticked | 124 |
| Without a checkbox | 3.12 (superseded) and 7.1 to 7.5 (R7, optional, not built) |

Tasks 3.10 and 5.17 cite the bodies of #23 and #31, which were not read (offline). The message of `1cd08a1` has the facts of 3.10, and the ledger fits one published run.

### Build & Tests Execution

Run on Windows, Python 3.12.16, with `UV_OFFLINE=1` and without `ANTHROPIC_API_KEY` or `NOMINA_ALLOW_SPEND`. The groups `embed` and `live` are not installed.

| Command | Exit | Observed result |
|---|---:|---|
| `uv run ruff format --check .` | 0 | 142 files already formatted |
| `uv run ruff check .` | 0 | All checks passed! |
| `uv run mypy` | 0 | Success: no issues found in 142 source files |
| `uv run pytest` | 0 | 1264 passed, 17 deselected; `app/core` coverage 100.00% (threshold 90%) |
| `uv run python -m eval run --check` | 0 | 30 receipts and 20 questions measured, the results of README.md are up to date |

The 17 deselected tests are the ones marked `live`, `ocr` or `embed`. None was run, so the committed vectors were not compared with the real model here. The earlier run of the `embed` tests is only on record (Engram #1209: 5 passed, difference 0).

Probes on temporary copies: the committed files pass `--check`; a repeated clause number and an edited count in the README each make it fail with exit 1.

### Spec Compliance Matrix: policy-questions

Test paths are under `tests/`. All of these tests passed.

| Requirement | Scenario | Evidence | Result |
|---|---|---|---|
| Fictitious policy document | One clause, one passage | `unit/core/test_policy_document.py:32` | COVERED |
| | Repeated clause number | `unit/core/test_policy_document.py:44` | COVERED |
| Policy consistent with the capacity rule | Example matches the code | `integration/test_policy_consistency.py:107`, `:114` | COVERED |
| | Document and code differ | `integration/test_policy_consistency.py:131` | COVERED |
| Lexical retrieval | Inflected word | `unit/infrastructure/test_bm25_retriever.py:37` | COVERED |
| | Equal relevance | `unit/infrastructure/test_bm25_retriever.py:45` | COVERED |
| | No shared word | `unit/infrastructure/test_bm25_retriever.py:54` | COVERED |
| Hybrid retrieval | Clause only in the embeddings ranking | `unit/infrastructure/test_hybrid_retriever.py:149`, case at `:92` | COVERED |
| | Both rankings count | same test, case at `:109` | COVERED |
| | Position beyond the first five | same test, case at `:75`; `:184` | COVERED |
| | Lexical ranking with fewer than five clauses | same test, case at `:125` | COVERED |
| | Empty lexical ranking | same test, case at `:63`; `:165` | COVERED |
| | Tie in the fusion | same test, case at `:69` | COVERED |
| Committed vectors | Clause changed | `unit/evaluation/test_policy_vectors.py:98` | COVERED |
| | Question without a vector | `unit/evaluation/test_policy_vectors.py:120` | COVERED |
| | Embedding model changed | `unit/evaluation/test_policy_vectors.py:128` | COVERED |
| | Model not installed | `integration/test_policy_retrieval.py:109`; `unit/evaluation/test_retriever_wiring.py:119` | COVERED |
| Question without a committed vector | New question, model installed | `unit/evaluation/test_retriever_wiring.py:84`; `unit/test_log_redaction.py:233` | COVERED (fake model) |
| | New question, model not installed | `unit/test_log_redaction.py:256`; `unit/evaluation/test_retriever_wiring.py:107` | COVERED |
| Answer contract | Response outside the contract | `unit/infrastructure/test_answer_schema.py:129`, `:142`, `:177`; `contract/test_answer_writer_contract.py:157` | COVERED |
| Ordered checks | Verified answer | `unit/core/test_citation_check.py:35` | COVERED |
| | Nothing retrieved | `unit/core/test_answer_question.py:48` | COVERED |
| | The model finds no answer | `unit/core/test_citation_check.py:41` | COVERED |
| | Answer without evidence | `unit/core/test_citation_check.py:78`, row at `:58` | COVERED |
| | Quote from another passage | same test, row at `:66` | COVERED |
| | One bad citation among several | same test, row at `:61` | COVERED |
| | Computed figure | same test, row at `:71` | COVERED |
| Three distinct outcomes | Withheld is not "not in the policy" | `unit/core/test_citation_check.py:84`; `unit/core/test_answer_question.py:104` | COVERED |
| Limits of the checks | Real but irrelevant quote | `unit/core/test_citation_check.py:232`; `unit/evaluation/test_policy_metrics.py:151` | COVERED |
| Recorded and replayed answers | Replay without credentials | `integration/test_policy_replay.py:32` | COVERED |
| | Passages changed | `unit/infrastructure/test_replay_answer_writer.py:132`, `:200` | COVERED |
| | Vectors changed, same message | `unit/infrastructure/test_replay_answer_writer.py:186` | COVERED |
| | Prompt or model changed | `unit/infrastructure/test_replay_answer_writer.py:151`, `:161` | COVERED |
| Shared spending limit | Run not approved | `unit/evaluation/test_record_command.py:337` | COVERED |
| | Receipts count against the limit | `unit/infrastructure/test_anthropic_answer_writer.py:114`; `unit/evaluation/test_record_command.py:477` | COVERED |
| | Question already recorded | `unit/evaluation/test_record_command.py:369` | COVERED |
| Trial calls kept apart | Trial call | `unit/evaluation/test_record_command.py:417` | COVERED |
| No question text in logs | Question with personal data | `unit/test_log_redaction.py:153`, `:177`; `unit/evaluation/test_record_command.py:496` | COVERED |

### Spec Compliance Matrix: policy-evaluation

| Requirement | Scenario | Evidence | Result |
|---|---|---|---|
| Question set | Expected answers exist in the policy | `unit/evaluation/test_policy_questions.py:102`; `integration/test_policy_consistency.py:200` | COVERED |
| | Unanswerable question with expected facts | `unit/evaluation/test_policy_questions.py:116` | COVERED |
| Freeze before the paid run | Trial question in the frozen set | `unit/evaluation/test_policy_questions.py:150`; `unit/evaluation/test_record_command.py:538` | COVERED |
| | Vectors changed after the paid run | `unit/evaluation/test_policy_runner.py:164` | COVERED |
| Hybrid fixed before it is measured | Result of the hybrid | Counts pinned by `integration/test_policy_retrieval.py:121`. Retrievers, vectors and settings unchanged since the measurement (`7f02495`, 2026-12-29 22:54 -0600). Decision of the user at `tasks.md:132`, also in Engram #1215 at 23:21, before the first paid call of the milestone (23:43) | COVERED (process: tests and records) |
| | Values fixed in advance | `unit/infrastructure/test_hybrid_retriever.py:160`; `integration/test_policy_retrieval.py:109` | COVERED |
| Answer metrics | Three retrievers | `unit/evaluation/test_policy_metrics.py:131`; `integration/test_policy_retrieval.py:121` | COVERED |
| | Only the hybrid feeds the answers | `unit/evaluation/test_retriever_wiring.py:74` | COVERED |
| | Every question is counted once | `unit/evaluation/test_policy_metrics.py:205`; `unit/evaluation/test_policy_runner.py:82` | COVERED |
| | Real quote, wrong answer | `unit/evaluation/test_policy_metrics.py:151` | COVERED |
| | Right fact, unaccepted clause | `unit/evaluation/test_policy_metrics.py:165` | COVERED |
| | Unanswerable question answered | `unit/evaluation/test_policy_metrics.py:184` | COVERED |
| | Invalid citation measured before the check | `unit/evaluation/test_policy_metrics.py:221` | COVERED |
| | Fact inside a longer number | `unit/evaluation/test_policy_metrics.py:173` | COVERED |
| Results as counts | Count with its total | `unit/evaluation/test_policy_table.py:78` | COVERED |
| Cost and latency per question | Every question made a call | `unit/evaluation/test_policy_table.py:129`, 20 calls | COVERED |
| | Question without a call | `unit/evaluation/test_policy_table.py:129`, 19 calls | COVERED |
| One run publishes both evaluations | Repeated run | `unit/evaluation/test_policy_publish.py:118` | COVERED |
| | Missing policy recording | `unit/evaluation/test_policy_publish.py:163` | COVERED |
| | Question that needs no recording | `unit/evaluation/test_policy_runner.py:115`; `unit/evaluation/test_policy_publish.py:219` | COVERED |
| | Stale vector | `unit/evaluation/test_policy_publish.py:280`, `:296` | COVERED |
| Results only from paid calls | Fake response | `unit/evaluation/test_policy_publish.py:181` | COVERED |
| | One call for two recordings | `unit/evaluation/test_policy_publish.py:190` | COVERED |
| Check mode | Stale or missing vector | `unit/evaluation/test_policy_publish.py:280` | COVERED |
| | Check without the embedding model | `unit/evaluation/test_policy_publish.py:137` | COVERED |
| | Unused policy recording | `unit/evaluation/test_policy_publish.py:203` | COVERED |
| | Trial recordings present | `unit/evaluation/test_policy_publish.py:240` | COVERED |
| | Check changed without a new recording | `unit/evaluation/test_policy_publish.py:249` | COVERED |
| Stated method and limits | Retriever adjusted after measuring | Not applicable. BM25 is identical to `149fe7b`, where it was measured, and the hybrid to `7f02495` | COVERED (not applicable: the condition did not occur) |
| | No adjustment | `unit/evaluation/test_readme_statements.py:145` pins both sentences of `README.md:89` and `:92`; their truth rests on the comparison above | COVERED |

**Scenarios**: 68 COVERED, 0 PARTIAL, 0 MISSING, of 68. Of these, 66 rest on a test alone, 1 on tests and records, and 1 is not applicable.

### Requirements

24 COVERED, 0 PARTIAL, 0 MISSING, of 24. Two of them, "Fictitious policy document" (`policy-questions`) and "Freeze before the paid run" (`policy-evaluation`), ask for the approval of the figures and are counted on the statement of the user about #21, together with the commit order. "Trial calls kept apart" is counted under its amended text (WARNING 1). The coverage table of `tasks.md` is right about the totals. Points checked beyond the scenarios:

| Requirement | Finding |
|---|---|
| Ordered checks | `app/core/citation_check.py:29-57` applies checks 2 to 7 in the order of the spec, each over every citation; check 1 is in `app/core/answer_question.py:72-76` |
| Freeze before the paid run | Policy and question set `210d179` (2026-12-29 21:21 -0600), prompt `4da8429` (23:36), freeze `f3b0314` (23:39), published run 2026-12-30 07:13. The policy, the questions, the vectors, the retrievers and the settings are identical from `f3b0314` to this worktree |
| Hybrid fixed before it is measured | In the slice branches: fusion `d6a2f4d` (22:34), vectors `9375073` (22:51), hybrid measured and wired `61209ef` (22:54) |
| Question set | The policy says nothing about an early payment fee, credit history, a guarantor or leaving the job (Q15 to Q18). The amounts of Q20 are not those of the example |
| Stated method and limits | Every item of the list is in `README.md:57-103` |
| Shared spending limit | One ledger, 61 calls (59 settled), USD 0.043659 of USD 5; Milestone 2 is 28 calls and USD 0.005054 |

### Published results, confirmed

Replayed from the recordings: hit@5 of 10 (BM25), 12 (embeddings) and 12 (hybrid) of 14; 11 of 14 correct; 6 of 6 not answered as expected; 0 of 20 wrong and shown. Q08 was not answered although its clause was sent. The clauses of Q13 and Q14 were not sent. The ledger fits one published run of 20 calls and two trial runs of 4.

### Success criteria of the proposal

| Criterion | Result | Evidence |
|---|---|---|
| CI passes without credentials | Met | `.github/workflows/ci.yml:30-53` uses no secret, and the same checks pass here without any. |
| Every answer shown has a verified citation | Met | `Answered` is built only after every check (`app/core/citation_check.py:52`); 11 answers shown, 12 of 12 citations valid |
| A test ties the policy to `CAPACITY_POLICY` | Met | `tests/integration/test_policy_consistency.py:107`, `:131`, `:152` |
| The table shows the agreed metrics | Met | `README.md:59-73` |
| Milestone 1 recordings and results unchanged | Met | `extraction.jsonl` has no difference with v0.1.0; the receipt tables are identical, and `tests/unit/evaluation/test_policy_publish.py:128` pins their hash |
| Total spend at most USD 5 | Met | USD 0.043659 |

### Coherence (Design)

| Decision | Followed? | Notes |
|---|---|---|
| D1 to D9, D12 to D25 | Yes | Read in the code. SUGGESTION 4 lists the details that changed |
| D10, recording level and key | Yes | `app/infrastructure/replay_answer_writer.py:35-59` |
| D11, no trial is overwritten | Yes | A new prompt version was used. Its recordings were left out, which the amended spec allows |
| Rollout, 400 lines per pull request | Yes | R4b and R5 were split as the plan allows |

### TDD Compliance

| Check | Result | Details |
|---|---|---|
| TDD evidence reported | Partial | Tables of R1 to R4b (4b.11) read in Engram #1209; the table of R5 was not read (SUGGESTION 2) |
| RED confirmed (tests exist) | Yes | Every test cited in the matrices of this report exists |
| GREEN confirmed (tests pass) | Yes | All of them pass in this run, except the ones marked `embed` or `live`, which were not run |
| Triangulation | Adequate | Parametrized cases with different expected values |
| Safety net | Reported | Baselines from R3b-1 on; R1 to R3 give one baseline per slice |

### Test Layer Distribution

Whole suite, Milestone 1 included: 1078 unit, 50 contract, 124 integration, 10 architecture and 2 smoke tests ran (1264). There is no end-to-end layer.

### Changed File Coverage

From the first pass, with `--cov=app --cov=eval`: 1263 passed, 99.71% in total. Every file created or changed by Milestone 2 is at 100%, except `eval/wiring.py` (95.37%, lines 196-211, the loader of SUGGESTION 1) and `eval/__main__.py` (97.22%, line 134, the entry point).

### Assertion Quality

No tautology was found in the suite. In the test files of the change that were read, no loop can pass over an empty collection unnoticed.

### Limits of this verification

- The paid calls, the `embed` tests and the pull request bodies were not checked, because this verification had to stay free and offline.
- In the first pass, one read-only query to GitHub (`gh run list`) was made by mistake, against that instruction. It showed CI as successful for `7b735c8`. No conclusion here depends on it.
- The untracked `apply-progress.md` of the main checkout was not read.

### Verdict

**PASS WITH WARNINGS.** The released code meets both specs and every success criterion, and every requirement and scenario is accounted for. The change can be archived. The warning asks only for an explicit approval of the amended sentence, and the five suggestions stay open as follow-ups.
