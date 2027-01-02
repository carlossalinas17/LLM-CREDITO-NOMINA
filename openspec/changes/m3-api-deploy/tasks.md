# Tasks: Demo API, Page and Deploy (Milestone 3)

Change `m3-api-deploy`. Slices S1 to S4 are the cut line (local app with one page, release v0.3.0, video, README, portfolio page); S5a (image, no AWS) and S5b (deploy) follow. Line forecasts, file lists and split points come from "File Changes" of `design.md`, except where its "Open Questions" replace it: S4 is one pull request and there are 11 merges (D26, the S4a and S4b rows and "12 merges" are stale). The specs win over the design. Longer than the 530-word budget of the tasks skill: the launch asked for the traceability of all 58 scenarios, a calendar and the conditional paths.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | About 1,920 to 2,280 production lines over 11 merges; cut line S1 to S4, 1,390 to 1,620. Tests and `uv.lock` are not counted |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | planning, S1, S2a, S2b, S2c, S3, S4, S5a, S5b, release, back-merge |
| Delivery strategy | ask-on-risk |
| Chain strategy | stacked-to-main (the trunk is `develop`) |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: stacked-to-main
400-line budget risk: High

Reason: S4 is the only pull request forecast above 400 and its `size:exception` is accepted; every other forecast is at most 290. At the 50% overrun seen in Milestone 2, S1 (420) and S5b (435) would pass 400: use their split points. A split adds a merge. The planning documents exceed 400 lines and are not counted, as in the S5-0 row of the design.

Risk per pull request: High when the forecast passes 350, Medium when a 50% overrun would pass 400, else Low.

| # | Pull request | Branch and base | Lines | Risk | Split point above 400 |
|---|---|---|---:|---|---|
| 1 | Planning, with S5-0 | feat/m3-api-deploy-planning into develop (from 7b735c8) | ~30 | Low | none |
| 2 | S1 | feat/s1-composition-root from develop | 230-280 | Medium | the three documents in their own PR |
| 3 | S2a | feat/s2a-receipt-results, stacked on S1 | 200-230 | Low | none named: ask |
| 4 | S2b | feat/s2b-sample-routes, stacked on S2a | 190-220 | Low | `errors.py` first |
| 5 | S2c | feat/s2c-local-upload, stacked on S2b | 180-210 | Low | none named: ask |
| 6 | S3 | feat/s3-policy-and-live, stacked on S2c | 220-260 | Low (paid path: guard reviewed first) | the guard first |
| 7 | S4 | feat/s4-demo-page, stacked on S3 | 370-420 | High | `size:exception` accepted |
| 8 | S5a | feat/s5a-container-image, stacked on S4 | 200-240 | Low | the two tools first |
| 9 | S5b | feat/s5b-lambda-deploy, stacked on S5a | 250-290 | Medium | templates, then workflow |
| 10 | Release | release/0.3.0 into main, merge commit | ~50-100 (estimated here, not by the design) | Low | none |
| 11 | Back-merge | main into develop, merge commit | 0 authored | Low | none |

The count of 11 is planning, eight slices, release and back-merge. The design's 12 counted S4a and S4b apart. The `AGENTS.md` amendments travel in S1 and in the release and add no pull request. A conditional path adds one: zip (fix/m3-zip-fallback, 110-160) or GitHub Pages (feat/m3-static-pages, 115-140).

### Suggested Work Units

Focused tests run as `uv run pytest <paths> --no-cov`; the coverage gate applies to the full run.

| Unit | Goal | Focused test paths | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| Planning | Budget template and gate record | `tests/unit/infra` | N/A: the user applies the stack at gate 1 | template, `gates.md`, its test, planning documents |
| S1 | Composition root in `app/`, same results | `tests/architecture tests/unit/test_composition.py tests/unit/test_labels.py tests/unit/evaluation` | `eval run --check` | the move and the three documents; revert if a result changes |
| S2a | Receipt result and labels | `tests/unit/api/test_presenters.py tests/unit/test_labels.py tests/unit/infrastructure/test_pdf_text_reader_lock.py` | N/A: no route yet | schemas, presenters, labels, constants, lock |
| S2b | Samples over HTTP, safe errors | `tests/unit/api tests/unit/infrastructure/test_in_memory_audit_log.py` | test client and a loopback server inside a test; no entry point yet | routes, service, errors, web dependencies |
| S2c | Local upload and limits | `tests/unit/api tests/unit/infrastructure/test_pdf_page_count.py` | `python -m app.api --local` with one upload | entry point, limits, upload route, page count |
| S3 | Call cap, questions, live mode | `tests/unit/infrastructure/test_spend_guard.py tests/unit/evaluation/test_record_command.py tests/unit/api` | a listed question in local replay; live only with stubs | guard (paid path), question routes, live pair; the ledger is never rolled back |
| S4 | The page | `tests/unit/api/test_page.py tests/unit/tools/test_ci_without_aws.py` | page from `python -m app.api`; tasks 4.10 to 4.13 | static files, page routes, launcher |
| S5a | Image built and proven in CI | `tests/unit/tools tests/unit/api/test_health.py tests/unit/api/test_public_entry.py` | CI job `image` | image files, tools, health, CI job |
| S5b | Templates and deploy workflow | `tests/unit/infra tests/unit/tools/test_deploy_workflow.py` | N/A until the release-branch run (Phase 9) | templates, workflow, dev dependencies; delete stacks and images |
| Release | True claims and v0.3.0 | `tests/unit/evaluation/test_readme_statements.py` | green deploy run, then FD.13 | version and documents |

## Calendar and cut order

Today is 2026-12-30 and the due date is 2027-01-02. Times are the author's local time.

| Day | Work | Gate or deadline | Merges |
|---|---|---|---|
| 2026-12-30, evening | Phase 0, S1, start S2a | none | planning, S1 |
| 2026-12-31 | S2a, S2b, S2c, S3, open S4; FD.1 and FD.2 can be done | Gate 1 by the end of the day (0.7, 0.8) | S2a, S2b, S2c, S3 |
| 2027-01-01 | S5b written (5b.1 to 5b.8), not merged | Gates 2 and 3 not decided; moved to 2027-01-02 by amendment 12 | none of this plan |
| 2027-01-02, first | 5b.9, 5b.10, FD.1 to FD.4, REL.1, FD.5 to FD.9, FD.12 | S5b merged and release branch cut early; gate 2 at 14:00; gate 3 at 18:00 | S5b |
| 2027-01-02, then | FD.10, FD.11, FD.13, FD.14, Phase 10 | Due date | release, back-merge |

If a day ends behind this plan, cut in this order: S5 (S5b first, then S5a: amendments A4 and A5), then the live mode (A6), then the styling (A7). Without S4, v0.2.0 stays the presentable release. While a review waits, stack the next slice on it.

Amendment 12 ("Spec issues" of `design.md`), accepted by the user on 2027-01-01: S5b is attempted instead of cut, with the new dates of gates 2 and 3.

## Conventions

- Spec keys: DA is `specs/demo-app/spec.md`, DD is `specs/demo-deploy/spec.md`. Requirement names are in quotes, scenario names in parentheses. D1 to D26 point to `design.md`.
- RED: write the test, run it, see it fail for the expected reason. GREEN: minimum code to pass. TRIANGULATE: add cases that a hard-coded GREEN would fail. REFACTOR: clean up with tests green.
- Tags: (user) only the user can do it: merges, console and repository settings, approvals, manual checks, the video. BLOCKED ON USER APPROVAL: a paid model call, or creating, changing or deleting AWS resources. Tick such a task when its evidence exists. The task of a manual scenario records the date and what was seen in `openspec/changes/m3-api-deploy/apply-progress.md` (gate records in `gates.md`), for the verify report.
- **GATE** (every slice and the release): run `uv sync --locked`, `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`, `uv run pytest` (at least 90% coverage of `app/core`) and `uv run python -m eval run --check`, and read every output. Then count changed lines of production files (`app/`, `eval/`, `tools/`, `infra/`, workflows, `Dockerfile`, HTML, CSS, JS, documents; tests and `uv.lock` excluded). Above 400: use the split point; with none, ask. S4 has its exception.
- **SHIP** (only when the user asks): Conventional Commits by work unit, with tests beside their code, no AI attribution or co-author trailers; push; open a PR into `develop` whose title is the squash message. The body states start, end, dependencies, follow-ups, out of scope, a dependency diagram with this PR marked, focused test and harness results and the rollback boundary. A stacked slice is rebased after its parent is squashed. If a push is rejected, stop and report. The user squash-merges, after checking which author email GitHub will record.

## Order and parallelism

```
planning --> S1 --> S2a --> S2b --> S2c --> S3 --> S4 --> S5a --> S5b --> release/0.3.0 --> main --> develop
```

- Tasks inside a slice are sequential. One writer works at a time; "parallel" means the order is free.
- Can start early: 3.1 to 3.3 (guard), 5a.1, 5a.2, 5a.6 and 5a.7 (tools).
- Gate 1 (user) runs beside S1 to S3. The manual page checks and the video come after S4 and before S5b.

## Phase 0: Planning pull request and gate 1

### S5-0: budget template and gate record (~30) | feat/m3-api-deploy-planning

- [x] 0.1 RED `tests/unit/infra/test_budget_template.py` (text checks, no YAML library yet): a monthly cost budget of USD 1 with an `ACTUAL` e-mail notification to the parameter `AlertEmail`, which has no default, and no e-mail address in the file (DD "Cost guard before any resource").
- [x] 0.2 GREEN `infra/budget.yaml` (design "Templates").
- [x] 0.3 Create `openspec/changes/m3-api-deploy/gates.md`: the three gates of DD "Paths and gates" with condition and next path, empty fields for date, local time, result, reason and next path, and a "Published path" line.
- [x] 0.4 GATE.
- [ ] 0.5 (user) Ask for SHIP `docs(openspec): plan the demo API, page and deploy` (planning documents, `gates.md`, budget template and its test); review.
- [ ] 0.6 (user) Squash-merge it into develop (planned for 2026-12-30), after checking the author email. Evidence: the merged PR.

Gate 1, by the end of 2026-12-31:

- [x] 0.7 (user) BLOCKED ON USER APPROVAL: sign in to AWS, check the payment method, create the stack `nomina-demo-budget` from `infra/budget.yaml` (read-only) with your own address as `AlertEmail`, never committed. Evidence: stack status and date (DD Alert first).
- [x] 0.8 (user) Decide gate 1 and record date, time, result, reason and next path (GitHub Pages if not met) in `openspec/changes/m3-api-deploy/gates.md`; commit it with the next slice (DD Gate not met).

## Phase 1: Composition root

### S1 (230-280) | needs planning | feat/s1-composition-root

- [x] 1.1 Baseline before any change: GATE passes on the base, and the results block and recordings are those of commit 7b735c8 (DA "Published results unchanged").
- [x] 1.2 RED `tests/architecture/test_app_imports.py`: a checker flags a canary import of `eval`, and no module of the app package imports `eval`.
- [x] 1.3 RED `tests/unit/test_composition.py`: `app.composition` offers the moved builders plus `load_policy`, `receipt_analysis`, `anthropic_extractor` and `anthropic_answer_writer`; the last two write no recording (stub client); `DATA_DIR` comes from the app settings (D1, D2).
- [x] 1.4 GREEN `git mv` of `eval/wiring.py` to `app/composition.py` and edit it (SDK and model imports stay inside their loaders); move `DATA_DIR` to `app/settings.py`; `eval/corpus/build.py` re-exports it (D1).
- [x] 1.5 GREEN new thin `eval/wiring.py` (trial store, `live_extractor` and `live_answer_writer` wrapping the bare builders in `Recording*`, `bedrock_client`, explicit re-exports); `eval/policy_questions.py` re-exports `load_policy`; `eval/runner.py` uses `receipt_analysis` (D2).
- [x] 1.6 RED then GREEN `tests/unit/test_labels.py`, `app/labels.py`: `FIELD_LABELS` moved from `eval/table.py`, which imports it; every field name has a label (D3).
- [x] 1.7 Point the patches of moved builders to `app.composition` in `tests/unit/evaluation/test_embed_command.py`, `tests/unit/evaluation/test_policy_publish.py`, `tests/unit/evaluation/test_policy_runner.py`, `tests/unit/evaluation/test_record_command.py` and `tests/unit/evaluation/test_retriever_wiring.py`; `bedrock_client` stays; no assertion changes.
- [x] 1.8 RED `tests/unit/evaluation/test_readme_statements.py`: the next steps of `README.md` (read-only) name Textract, scans, S3 and DynamoDB, and no other text says they are built (DD "True claims": Cut services).
- [x] 1.9 GREEN `README.md` (Spanish), `AGENTS.md` (the S1 rows of the proposal) and `openspec/config.yaml` (state, planned cloud).
- [x] 1.10 REFACTOR; GATE; results block and `data/synthetic/recordings/` (read-only) byte for byte as at 7b735c8 (DA Results after the move).
- [ ] 1.11 (user) Ask for SHIP `refactor(app): move the composition root into app`; review; squash-merge.

## Phase 2: Receipt results

### S2a (200-230) | needs S1 | feat/s2a-receipt-results

- [x] 2a.1 RED `tests/unit/test_labels.py`: every `ReviewReason`, `IdentifierProblem`, `WithheldReason`, origin, mode and demo sample has a Spanish label (D3).
- [x] 2a.2 GREEN `app/labels.py`; in `app/settings.py` the six `DEMO_SAMPLES` (D17) and the byte, page and character limits (design "Limits").
- [x] 2a.3 RED `tests/unit/api/test_presenters.py`, real analyses of synthetic receipts with a `FakeExtractor`: DA "Receipt result" (Clean receipt: evidence, accepted, capacity in integer cents; Altered net pay: value as read, failed rule, no amount; Only the XML shows the difference; Field without evidence).
- [x] 2a.4 GREEN `app/api/__init__.py`, `app/api/schemas.py` (`ReceiptResult`: origin, each field as read and as decided, capacity calculated or withheld without an amount key) and `app/api/presenters.py` (D5).
- [x] 2a.5 TRIANGULATE `tests/unit/api/test_presenters.py`: an absent optional field is `absent`; extraordinary payroll is withheld; no model means origin `not_called`.
- [x] 2a.6 RED then GREEN `tests/unit/infrastructure/test_pdf_text_reader_lock.py`, `app/infrastructure/pdf_text_reader.py`: one module lock around every PDFium call (D11).
- [x] 2a.7 REFACTOR; GATE.
- [ ] 2a.8 (user) Ask for SHIP `feat(api): map receipt analyses to Spanish results`; review; squash-merge.

## Phase 3: Sample routes and safe errors

### S2b (190-220) | needs S2a | feat/s2b-sample-routes

- [x] 2b.1 Add `fastapi`, `uvicorn`, `python-multipart` to dependencies and `httpx` to dev in `pyproject.toml`; `uv lock` (`uv.lock`); check their types under strict mypy (D4).
- [x] 2b.2 RED `tests/unit/api/test_errors.py`: every code has one fixed Spanish message; validation, 404 and 405 bodies hold only code and message, without the RFC `ZUQX850230AB4` sent in the request, through a test-only route with a body until S3 (DA "No input in errors, logs or URLs": Invalid request with personal data).
- [x] 2b.3 GREEN `app/api/errors.py` and the error labels in `app/labels.py` (design "Errors").
- [x] 2b.4 RED `tests/unit/api/test_unexpected_error.py`: an analysis raising with that RFC in its message gives a generic 500; `caplog` and stderr hold neither; one log line per request with method, route template, status and milliseconds (DA Unexpected error; D9).
- [x] 2b.5 GREEN the outermost middleware in `app/api/app.py`, which logs the exception type only.
- [x] 2b.6 RED `tests/unit/api/conftest.py` (temporary copy of the data, samples rendered by the corpus builder) and `tests/unit/api/test_sample_routes.py`: the catalog; each sample answers as recorded with AWS and key variables unset and no outbound network (DA "Samples and listed questions": Every listed item has a result; Unknown id, not repeated); the six ids of D17 give the expected results with the committed recordings, else pick another candidate (DA Clean receipt, Altered net pay, Only the XML shows the difference).
- [x] 2b.7 RED `tests/unit/api/test_sample_routes.py`: a question in a query string is refused and no log line has it (DA Question in the URL); a sample has origin `recorded` (DA "Visible origin": Origin in the API).
- [x] 2b.8 GREEN `app/api/config.py` (`Mode`), `app/api/service.py` (replay use cases, catalog, unknown item; no FastAPI import) and `app/api/app.py` (`create_app`, catalog and sample routes) (D5).
- [x] 2b.9 RED then GREEN `tests/unit/api/test_concurrency.py`: 20 simultaneous requests through `httpx.AsyncClient` each give the result of their sample (DA "Simultaneous requests": Several receipts at once).
- [x] 2b.10 RED then GREEN `tests/unit/infrastructure/test_in_memory_audit_log.py`, `app/infrastructure/in_memory_audit_log.py`: `max_entries` 1,000 (design "Logging").
- [x] 2b.11 CHECK D9, unverified: in `tests/unit/api/test_unexpected_error.py` run the app under a real `uvicorn` server on loopback with a raising service: no traceback or message in its output. Note the result in `openspec/changes/m3-api-deploy/apply-progress.md`.
- [x] 2b.12 REFACTOR; GATE.
- [ ] 2b.13 (user) Ask for SHIP `feat(api): analyze the sample receipts over HTTP`; review; squash-merge.

## Phase 4: Local upload and limits

### S2c (180-210) | needs S2b | feat/s2c-local-upload

- [x] 2c.1 RED `tests/unit/api/test_config.py`: no option gives public mode, which never reads the key; local mode accepts 127.0.0.1, localhost and ::1 and refuses 0.0.0.0 with the cause (DA "Use and answer modes": Nothing configured, Local mode on another address; D6, D7).
- [x] 2c.2 GREEN `app/api/config.py` (`demo_config`, `ConfigRefused`) and `app/api/__main__.py` (`--local`, `--host`, refusal before the server starts, access log off).
- [x] 2c.3 RED `tests/unit/api/test_limits.py`: received bytes are counted, not Content-Length; 413 above both file limits plus 64 KB on upload and above 16 KB elsewhere (DA "Input limits"; D10).
- [x] 2c.4 GREEN `app/api/limits.py`, wired in `app/api/app.py`.
- [x] 2c.5 CHECK D10, unverified: a case in `tests/unit/api/test_limits.py` proves that the cap acts before the framework reads the form. Note the result in `openspec/changes/m3-api-deploy/apply-progress.md`.
- [x] 2c.6 RED then GREEN `tests/unit/infrastructure/test_pdf_page_count.py`, `app/infrastructure/pdf_text_reader.py`: `page_count` under the lock; `None` for a file that is not a PDF.
- [x] 2c.7 RED `tests/unit/api/test_upload.py`, local replay: a PDF over 5 MB, 6 pages or XML over 1 MB states its limit (DA PDF over a limit); a 1 MB PNG is in review as unreadable with origin `not_called` (Image instead of a PDF, Origin in the API); a readable unrecorded PDF gives 409 `no_recording`, not a review or a 500 (DA "Content without a recording": Receipt without a recording).
- [x] 2c.8 RED `tests/unit/api/test_upload.py`: public mode with a key in the environment refuses the upload with 403 and reads no document (DA Nothing configured); in local mode a foreign `Host` or a missing `X-Requested-With: nomina-demo` header gives 403 (D8).
- [x] 2c.9 RED `tests/unit/api/test_upload.py`: temporary and data directories are unchanged after an upload over 1 MB (DA "Requests leave no data behind"; checks the unverified temporary file of the framework).
- [x] 2c.10 GREEN the upload route in `app/api/app.py`, `analyze_upload` in `app/api/service.py`, codes in `app/api/errors.py` and `app/labels.py`.
- [x] 2c.11 REFACTOR; GATE; run `python -m app.api --local` and upload a rendered sample: recorded result.
- [ ] 2c.12 (user) Ask for SHIP `feat(api): accept uploads only on this machine`; review; squash-merge.

## Phase 5: Call cap, policy questions, live mode

### S3 (220-260) | needs S2c | feat/s3-policy-and-live

Part A, the spend guard: first work unit, reviewed on its own because it touches the paid path.

- [x] 3.1 RED `tests/unit/infrastructure/test_spend_guard.py`: with `max_calls=91`, 91 calls and money left, `reserve` raises `CallCapReached`, a `SpendStopped`, and writes nothing; settled and unsettled calls count; without `max_calls` nothing changes (DA "Cap of 30 live calls": Cap reached with money left).
- [x] 3.2 RED `tests/unit/infrastructure/test_spend_guard.py`: two threads on 90 calls give one reservation (Two requests for the last call); a call added by another guard between `reserve` and `settle` is kept and counted (Call made by another command); `settle` keeps the worst case when its entry changed (D14).
- [x] 3.3 GREEN `app/infrastructure/spend_guard.py`: lock, re-read in `reserve`, `settle` and `spent`, `max_calls`, `CallCapReached` (D13, D14).
- [x] 3.4 RED `tests/unit/evaluation/test_record_command.py`: `eval record` for receipts, `policy` and `policy-trials` makes no call on a ledger of 91 and only one on 90, and shows the cap message (DA "Cap of 30 live calls", commands; the spec has no scenario for it).
- [x] 3.5 GREEN `MAX_LEDGER_CALLS = 61 + 30` in `app/settings.py`, passed by `spend_guard` in `app/composition.py`, so every command is capped (D13).
- [x] 3.6 REFACTOR; GATE for the guard alone; keep it as the first commit of the slice.

Part B, questions and live mode.

- [x] 3.7 RED `tests/unit/api/test_policy_presenters.py`: DA "Policy result" (Checked citation; Not in the policy and withheld are distinct, with a recording built by the test and no rejected text).
- [x] 3.8 GREEN `PolicyResult` in `app/api/schemas.py`, `app/api/presenters.py` and `app/labels.py`.
- [x] 3.9 RED `tests/unit/api/test_question_routes.py`, public and local replay: the 20 frozen questions are listed and answer as recorded (Every listed item); Unknown id; invalid body with the RFC (Invalid request with personal data); question in the URL (Question in the URL); public free text refused (Nothing configured); a new question gives `no_recording` with and without the embedding model (New question in replay); 301 characters or only spaces state the limit (Question over the limit).
- [x] 3.10 GREEN both question routes in `app/api/app.py`, `answer_listed` and `answer_free` in `app/api/service.py` with `policy_retriever` in replay (D16), codes in `app/api/errors.py`.
- [x] 3.11 CHECK: whether any listed question is withheld, to show on the page. Note it in `openspec/changes/m3-api-deploy/apply-progress.md`.
- [x] 3.12 RED `tests/unit/api/test_config.py`: `--live` without `--local` stops before serving (Live calls in public mode); without `NOMINA_ALLOW_SPEND=1` it stops, names it and makes no call (DA "Approved live calls": One confirmation missing).
- [x] 3.13 GREEN `app/api/config.py` (`local_live`, `approve`) and `app/api/__main__.py` (`--live`, client built before the server starts).
- [x] 3.14 RED `tests/unit/api/test_live_routes.py` with `StubMessagesClient`, `StubEmbeddingModel` and a temporary ledger: origin `live` for upload and free text, listed items stay `recorded` (Origin in the API; D12); a PNG and 301 characters make no call (Image instead of a PDF, Question over the limit); 128 tokens give `question_too_long_for_model` without a call (Question too long for the embedding model).
- [x] 3.15 RED `tests/unit/api/test_live_routes.py`: a timeout gives `live_call_failed`, not an outcome, counted at worst case (Provider does not respond); a missing model gives `embedding_model_missing` without a call (Embedding model missing); cap and budget give distinct codes (Cap reached with money left); two simultaneous requests at 90 make one call (Two requests for the last call); a call added after start counts (Call made by another command).
- [x] 3.16 RED `tests/unit/api/test_live_routes.py`: after one live receipt and one live question the ledger has two more calls, every other data file is byte for byte the same and there is no new temporary file (Live calls and the recordings).
- [x] 3.17 GREEN the live pair in `app/api/service.py` with `anthropic_extractor`, `anthropic_answer_writer` and `answering_retriever`, never the `Recording*` wrappers; error mapping by type in `app/api/errors.py` (D12, D15).
- [x] 3.18 REFACTOR; GATE.
- [ ] 3.19 (user) Ask for SHIP `feat(api): answer policy questions and allow approved live calls`; review; squash-merge.

## Phase 6: The page

### S4 (370-420, size:exception) | needs S3 | feat/s4-demo-page

- [x] 4.1 RED `tests/unit/api/test_page.py`, public: the served HTML has the three notices, the sentence that the rules run on each request, both panels, no file input and no text area; the catalog has the lists (DA "One page in Spanish": Public page; "Visible origin").
- [x] 4.2 RED `tests/unit/api/test_page.py`: local modes add upload and free text with the synthetic-receipts notice; every response has the Content-Security-Policy of the design; the script has no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` or `eval(` and sends the D8 header (Markup in a value; D18).
- [x] 4.3 GREEN page and static routes and the CSP header in `app/api/app.py`; `app/api/static/index.html`, `app/api/static/local-controls.html`.
- [x] 4.4 GREEN `app/api/static/app.js`: `createElement` and `textContent` only; columns "Lo que leyó el modelo" and "Lo que decidieron las reglas" with the origin beside the heading; cents formatted by splitting digits, no arithmetic.
- [x] 4.5 GREEN `app/api/static/app.css`.
- [x] 4.6 Add the test-only launcher `tests/manual_live_app.py`: local live mode on loopback with a stub provider and temporary data and ledger, which writes the synthetic PDFs to upload; the stub returns fields from which the rules compute a capacity of 280,000 cents for one, and the name `<img src=x onerror=alert(1)>` for another; no key, no paid call.
- [x] 4.7 RED then GREEN `tests/unit/tools/test_ci_without_aws.py`: a checker rejects a workflow with an AWS action, secret or `id-token: write`, and `.github/workflows/ci.yml` (read-only) passes (DD "Paths and gates": AWS not available).
- [x] 4.8 REFACTOR; GATE; load the page from `python -m app.api`.
- [ ] 4.9 (user) Ask for SHIP `feat(ui): add the demo page` as one PR marked `size:exception`; review; squash-merge.

Manual checks and video: run the checks on the S4 branch while its PR is in review, so a fix joins that PR; all of it before any S5b task.

- [ ] 4.10 (user) DA Origin on the page: on a desktop and a phone (public mode on the local network with `--host 0.0.0.0`) "Respuesta grabada" is beside the result; with the launcher a live result shows "Respuesta en vivo".
- [ ] 4.11 (user) DA Failed rule on the page: the altered-net-pay sample shows the read value beside the failed rule and "Capacidad no calculada" with its reason, not an amount.
- [ ] 4.12 (user) DA Amount on the page: the 280,000 cents of the launcher print as `$2,800.00`.
- [ ] 4.13 (user) DA Markup in a value: the characters are printed and nothing runs.
- [ ] 4.14 (user) BLOCKED ON USER APPROVAL: decide whether the video shows one live question. If yes, approve that run, make it from an up-to-date checkout with your own key and `NOMINA_ALLOW_SPEND=1` (`uv run --isolated --locked --group live --group embed python -m app.api --local --live`), and commit `data/synthetic/recordings/spend-ledger.json`. Evidence: the decision and any new ledger call.
- [ ] 4.15 (user) Record the video. It makes no deployment claim; REL.9 adds the published path.

## Phase 7: Container image

### S5a (200-240) | needs S4 | feat/s5a-container-image

- [x] 5a.1 RED `tests/unit/tools/test_secret_scan.py`: AWS and Anthropic key formats built at run time are found and clean text passes (DD "Contents of the public package": No credential).
- [x] 5a.2 GREEN `tools/secret_scan.py`; run it over `git ls-files` in the job `quality` of `.github/workflows/ci.yml`.
- [x] 5a.3 RED `tests/unit/api/test_health.py`: health gives public mode and the commit and nothing of the environment (DD "Health check": Valid data); unparsable recordings or missing samples give 503 on health and every API route (Damaged data, Image that cannot answer).
- [x] 5a.4 GREEN `self_check` in `app/api/service.py`; health and the not-ready app in `app/api/app.py`; commit read from the file `COMMIT` (D19).
- [x] 5a.5 RED then GREEN `tests/unit/api/test_public_entry.py`, `app/api/public.py`: always public, reads no variable, refuses an upload with a key set (Mode cannot be widened by a key; D6).
- [x] 5a.6 RED `tests/unit/tools/test_container_smoke.py`: the script fails on a failed health check, another commit, an empty list, a result not recorded, an accepted upload, an excluded path or package, or a key (Excluded contents; DD "Verified deployment": Another version answers).
- [x] 5a.7 GREEN `tools/container_smoke.py`, standard library only (D22).
- [x] 5a.8 GREEN `Dockerfile` (two stages, no default groups, corpus generated in the first, `COMMIT`, adapter line, `uvicorn` on port 8080), allowlist `.dockerignore`, `.gitignore` (D20, D21).
- [x] 5a.9 GREEN job `image` in `.github/workflows/ci.yml`: build, report the size, run without network and with a read-only file system except the temporary directory, pipe the smoke script into `docker exec` (DD "Package proven without AWS": Container in CI).
- [x] 5a.10 CHECK, unverified: base image pinned by digest, the adapter reaching the app on loopback, the image size. Note them in `openspec/changes/m3-api-deploy/apply-progress.md`.
- [x] 5a.11 REFACTOR; GATE; the job `image` is green on the pull request.
- [ ] 5a.12 (user) Ask for SHIP `feat(deploy): build and test the container image`; review; squash-merge.

## Phase 8: Templates and deploy workflow

### S5b (250-290) | needs S5a and gate 1 | feat/s5b-lambda-deploy

- [x] 5b.1 Add `pyyaml` and `types-pyyaml` to dev in `pyproject.toml`; `uv lock` (`uv.lock`) (D4).
- [x] 5b.2 RED `tests/unit/infra/test_deploy_templates.py` (PyYAML with constructors for the CloudFormation tags): rate 2, burst 10, log retention 14 days; no function URL, credential, 12-digit number, S3 bucket, DynamoDB table, Textract permission or API key setting (DD "Limited public endpoint": Deployment definition).
- [x] 5b.3 RED `tests/unit/infra/test_deploy_templates.py`: exactly the statements and trust conditions of the table; `*` only on `ecr:GetAuthorizationToken` with its comment; no wildcard action, IAM change, create or delete (DD "Least-privilege roles": Role permissions).
- [x] 5b.4 GREEN `infra/bootstrap.yaml` (image repository with its policy and a lifecycle keeping 3, OIDC provider, deploy role) (D23).
- [x] 5b.5 GREEN `infra/app.yaml` (log group, execution role, image function of 512 MB and 15 s without reserved concurrency, HTTP API with a throttled stage, invoke permission, output `ApiUrl`) (D25).
- [x] 5b.6 RED `tests/unit/tools/test_deploy_workflow.py`: starts only by hand and on a push to a release branch; one job in environment `demo`; actions pinned; `id-token: write`; deploy by digest; smoke test of `DEMO_URL` with the commit, one sample and one question (DD "Verified deployment"; D24).
- [x] 5b.7 GREEN `.github/workflows/deploy.yml` (design "Workflow steps"; without a function the run writes the image URI and fails).
- [x] 5b.8 CHECK, unverified: the action that assumes the role and its pin, the AWS CLI on the runner, the ECR read actions that `UpdateFunctionCode` may need. Note them in `openspec/changes/m3-api-deploy/apply-progress.md`.
- [x] 5b.9 REFACTOR; GATE.
- [ ] 5b.10 (user) Ask for SHIP `feat(deploy): deploy the image to Lambda behind an HTTP API`; review; squash-merge.

## Phase 9: Release branch and first deploy

The FD (first deploy) tasks need S5b (amendment A4 removes them otherwise), except the gate records FD.8 and FD.9, which always apply, and FD.14 while an AWS resource exists. REL.1 is always done. Record gates and results in `gates.md`, committed on the release branch. A deployment fix found on the way is a `fix(deploy):` commit on the release branch, when the user asks; it reaches develop with the back-merge.

- [ ] FD.1 (user) Create the GitHub environment `demo`: deployment branches main and release/*, yourself as required reviewer. Evidence: the rule.
- [ ] FD.2 (user) Read the OIDC subject prefix with gh api repos/{owner}/{repo}/actions/oidc/customization/sub and keep it for the stack parameter, outside the repository.
- [ ] FD.3 (user) BLOCKED ON USER APPROVAL: check that the budget alert exists and record its date in `openspec/changes/m3-api-deploy/gates.md` (DD Alert first), then create `nomina-demo-bootstrap` from `infra/bootstrap.yaml` (read-only) with the subject of FD.2, in us-east-1 (assumed region), accepting the IAM acknowledgement.
- [ ] FD.4 (user) Set the environment secret `AWS_DEPLOY_ROLE_ARN` (output `DeployRoleArn`) and the variable `AWS_REGION`; check the account concurrency quota (console or `aws lambda get-account-settings`).
- [ ] REL.1 On the user's request: cut release/0.3.0 from develop, set version 0.3.0 in `pyproject.toml`, `uv lock` (`uv.lock`), GATE, push.
- [ ] FD.5 (user) BLOCKED ON USER APPROVAL: approve run 1: it runs the workflow file of the pushed branch (the unverified assumption; if not, take section F), prints its subject, publishes the image and fails by design. Evidence: date and result.
- [ ] FD.6 (user) BLOCKED ON USER APPROVAL: create `nomina-demo-app` from `infra/app.yaml` (read-only) with the `ImageUri` of run 1; copy `ApiUrl`.
- [ ] FD.7 (user) BLOCKED ON USER APPROVAL: set the variable `DEMO_URL` and re-run: green means the URL answers with the deployed commit, one sample and one question (gate 2).
- [ ] FD.8 (user) At 14:00 on 2027-01-02 decide gate 2 and record it in `openspec/changes/m3-api-deploy/gates.md`: zip only if the cause is established as the image or registry, else GitHub Pages (DD Gate not met).
- [ ] FD.9 (user) At 18:00 on 2027-01-02 decide gate 3 and record it with the published path in `openspec/changes/m3-api-deploy/gates.md` (DD Gate not met).
- [ ] FD.10 (user) DD Workflow outside the protected environment: a throwaway branch with a temporary push job without an environment and a temporary repository secret asks for the deploy role and AWS denies it; delete both.
- [ ] FD.11 (user) DD No stored key: list repository and environment secrets and variables; none is an AWS or Anthropic key.
- [ ] FD.12 (user) DD Measurements: with the function idle, time the first request and read the image size; record both with the date in `README.md` on the release branch.
- [ ] FD.13 (user) DD Public URL: from another network the page shows a recorded result, and an upload sent directly to the API is refused.
- [ ] FD.14 (user) DD Abandoned path: confirm in the console that no stack, image or resource of an unpublished path remains, delete any that does, and record it in `openspec/changes/m3-api-deploy/gates.md`.

## Phase 10: Claims and release v0.3.0

- [ ] REL.2 RED `tests/unit/evaluation/test_readme_statements.py`: a constant names the published path (container, zip, static or none); without a verified AWS URL neither `README.md` (read-only) nor `AGENTS.md` (read-only) says the demo is deployed on AWS and the README lists the deployment as a next step (DD "True claims": S5 does not ship); the README says the public demo replays recorded replies.
- [ ] REL.3 GREEN `README.md` (Spanish: what was published, replay only, how to run it, next steps), `AGENTS.md` (Milestone 3 row, API row, delivery line, commands that were run) and `openspec/config.yaml` (state).
- [ ] REL.4 Apply every dated amendment that applies (A1 to A7, below) and delete its tasks from this file. Evidence: the commit.
- [ ] REL.5 GATE; check the proposal success criteria: results and recordings as at 7b735c8, at most 30 live calls, ledger at most USD 5 (DA Results after the move).
- [ ] REL.6 (user) Ask for SHIP of the release: PR from release/0.3.0 into main, merged with a **merge commit**, never squash, after checking the author email.
- [ ] REL.7 On the user's request, tag v0.3.0 on that merge commit and push the tag.
- [ ] FD.15 (user) BLOCKED ON USER APPROVAL: run `.github/workflows/deploy.yml` (read-only) by hand from main, approve it, check that health gives the tagged commit, and repeat FD.13. Needs S5b.
- [ ] REL.8 (user) Merge main back into develop through a PR with a merge commit.
- [ ] REL.9 (user) DD Material outside the repository: publish the portfolio page, add to the video a closing caption with the published path, and compare both with the README.

## Conditional paths

A section stays only while its path is possible. Remove it with the named amendment. CI and the branch policy accept pull requests only into develop and main, so a conditional PR goes into develop and is then merged into release/0.3.0.

### Z: zip fallback | only if gate 2 fails with the cause established as the image or registry

Not taken: **A1**, a dated note in DD naming the gate decision, and delete this section.

- [ ] Z.1 (user) BLOCKED ON USER APPROVAL: delete the stack `nomina-demo-app`, the images and the repository (DD Abandoned path).
- [ ] Z.2 RED `tests/unit/infra/test_deploy_templates.py`: the zip variant passes the same checks and the deploy role has no image permission (Role permissions).
- [ ] Z.3 GREEN `infra/app-zip.yaml` (zip package with an inline placeholder, no bucket) and `infra/bootstrap.yaml` without the repository, its policy and the ECR statements.
- [ ] Z.4 RED then GREEN `tests/unit/api/test_lambda_handler.py`, `app/api/lambda_handler.py` with Mangum added to `pyproject.toml`; check payload 2.0 in the released version (partly verified).
- [ ] Z.5 GREEN the zip build in `.github/workflows/deploy.yml`, with the same exclusions and smoke checks as the image.
- [ ] Z.6 GATE.
- [ ] Z.7 (user) Ask for SHIP `fix(deploy): ship the zip package`; review; merge.
- [ ] Z.8 (user) BLOCKED ON USER APPROVAL: update the bootstrap stack, create the function from the variant, set the new URL in `DEMO_URL`, run until green; record it in `openspec/changes/m3-api-deploy/gates.md`.

### G: GitHub Pages | if gate 1 fails, gate 2 fails for another cause, or gate 3 fails

Not taken: **A2** removes DD "Static fallback", and delete this section. Taken: A4 also applies.

- [ ] G.1 RED `tests/unit/api/test_export.py`: the exported results equal those of the public app for every listed item (Same results); the page has the build date and the computed-at-publication notice, not the run-on-each-request sentence, and no upload or free text (Label of the static site).
- [ ] G.2 GREEN `app/api/export.py` and the static mode in `app/api/static/app.js` and `app/api/static/index.html`.
- [ ] G.3 GREEN `.github/workflows/pages.yml` (corpus, export, pinned Pages actions, the triggers of `.github/workflows/deploy.yml` (read-only)).
- [ ] G.4 GATE.
- [ ] G.5 (user) Ask for SHIP `feat(deploy): publish the static demo`; review; merge.
- [ ] G.6 (user) Set Pages to GitHub Actions, run it from the release branch, check the notices; record the published path in `openspec/changes/m3-api-deploy/gates.md`.
- [ ] G.7 (user) BLOCKED ON USER APPROVAL: delete any AWS resource of an abandoned path, images included, and confirm it in the console (DD Abandoned path).

### F: first-deploy alternatives | only if run 1 does not run the workflow of the pushed branch

Not taken: **A3**, a dated note under DD "Verified deployment" that run 1 proved the assumption, and delete this section.

- [ ] F.1 (user) Choose and record in `openspec/changes/m3-api-deploy/gates.md`: (a) a hotfix PR adding only the workflow to main; (b) release v0.3.0 without deployment claims, deploy from main, then v0.3.1 with them; (c) deploy after the release on 2027-01-02, moving both AWS gates by a day.
- [ ] F.2 Prepare the choice: (a) `.github/workflows/deploy.yml` alone on hotfix/m3-deploy-workflow; (b) the v0.3.1 version and claims in `pyproject.toml` and `README.md`; (c) amended gate dates in `openspec/changes/m3-api-deploy/specs/demo-deploy/spec.md`.
- [ ] F.3 (user) Review and merge what F.2 prepared ((a) into main with a merge commit and back into develop; (b) as a release; (c) into develop) and record it in `openspec/changes/m3-api-deploy/gates.md`.

### Cut and not-taken amendments

Each is dated and written before verify. A removed requirement also leaves the coverage table.

| Id | When | Spec change | Unticked tasks removed |
|---|---|---|---|
| A1 | zip not taken | note in DD with the gate decision | section Z |
| A2 | GitHub Pages not taken | DD removes "Static fallback" | section G |
| A3 | run 1 proved the assumption, or there is no first deploy | note under DD "Verified deployment" (none when A4 removes it) | section F |
| A4 | S5b not taken (gate or time) | DD removes "Limited public endpoint", "Least-privilege roles", "Verified deployment", and "Cost guard before any resource" once no AWS resource is left | 5b.1 to 5b.10, FD.1 to FD.7, FD.10 to FD.13, FD.15 (FD.8 and FD.9 stay; FD.14 stays while a resource exists) |
| A5 | S5a also cut | DD removes "Contents of the public package", "Package proven without AWS", "Health check" | 5a.1 to 5a.12 |
| A6 | live mode cut | DA removes "Approved live calls" and every live column, row and clause, restates the cap scenarios at the guard and the other scenarios for replay | 3.12 to 3.17 and 4.14; 3.1 to 3.6 stay (they cap `eval record`). 4.6 then serves temporary recordings in local replay and 4.10 drops its live half |
| A7 | styling cut | dated note in DA | 4.5 |

## Coverage

24 requirements and 59 scenarios; 12 scenarios are manual. Each has at least one task. Scenario 59 was added by the correction of S3b, after its independent verification; it has no task of its own and is listed last so the other numbers stay.

| # | Requirement | Scenario | Tasks |
|---:|---|---|---|
| 1 | DA Published results unchanged | Results after the move | 1.1, 1.10, REL.5 |
| 2 | DA Use and answer modes | Nothing configured | 2c.1, 2c.8, 3.9 |
| 3 | DA Use and answer modes | Live calls in public mode | 3.12, 3.13 |
| 4 | DA Use and answer modes | Local mode on another address | 2c.1, 2c.2 |
| 5 | DA Samples and listed questions | Every listed item has a result | 2b.6, 3.9 |
| 6 | DA Samples and listed questions | Unknown id | 2b.6, 3.9 |
| 7 | DA Receipt result | Clean receipt | 2a.3, 2b.6 |
| 8 | DA Receipt result | Altered net pay | 2a.3, 2b.6 |
| 9 | DA Receipt result | Only the XML shows the difference | 2a.3, 2b.6 |
| 10 | DA Receipt result | Field without evidence | 2a.3 |
| 11 | DA Policy result | Checked citation | 3.7, 3.8 |
| 12 | DA Policy result | Not in the policy and withheld are distinct | 3.7, 3.8 |
| 13 | DA Content without a recording | Receipt without a recording | 2c.7, 2c.10 |
| 14 | DA Content without a recording | New question in replay | 3.9, 3.10 |
| 15 | DA Input limits | PDF over a limit | 2c.3, 2c.4, 2c.7 |
| 16 | DA Input limits | Image instead of a PDF | 2c.7, 3.14 |
| 17 | DA Input limits | Question over the limit | 3.9, 3.14 |
| 18 | DA Input limits | Question too long for the embedding model | 3.14, 3.17 |
| 19 | DA No input in errors, logs or URLs | Invalid request with personal data | 2b.2, 3.9 |
| 20 | DA No input in errors, logs or URLs | Unexpected error | 2b.4, 2b.5, 2b.11 |
| 21 | DA No input in errors, logs or URLs | Question in the URL | 2b.7, 3.9 |
| 22 | DA Requests leave no data behind | Live calls and the recordings | 2c.9, 3.16 |
| 23 | DA Approved live calls | One confirmation missing | 3.12, 3.13 |
| 24 | DA Approved live calls | Provider does not respond | 3.15, 3.17 |
| 25 | DA Approved live calls | Embedding model missing | 3.15, 3.17 |
| 26 | DA Cap of 30 live calls | Cap reached with money left | 3.1, 3.4, 3.5, 3.15 |
| 27 | DA Cap of 30 live calls | Two requests for the last call | 3.2, 3.15 |
| 28 | DA Cap of 30 live calls | Call made by another command | 3.2, 3.15 |
| 29 | DA Simultaneous requests | Several receipts at once | 2a.6, 2b.9 |
| 30 | DA Visible origin | Origin in the API | 2b.7, 2c.7, 3.14 |
| 31 | DA Visible origin | Origin on the page (manual) | 4.1, 4.4, 4.10 |
| 32 | DA One page in Spanish | Public page | 4.1, 4.3 |
| 33 | DA One page in Spanish | Failed rule on the page (manual) | 4.11 |
| 34 | DA One page in Spanish | Amount on the page (manual) | 4.6, 4.12 |
| 35 | DA One page in Spanish | Markup in a value (manual) | 4.2, 4.6, 4.13 |
| 36 | DD Contents of the public package | Excluded contents | 5a.6, 5a.8, 5a.9 |
| 37 | DD Contents of the public package | No credential | 5a.1, 5a.2, 5a.6 |
| 38 | DD Contents of the public package | Mode cannot be widened by a key | 5a.5 |
| 39 | DD Package proven without AWS | Container in CI | 5a.9 |
| 40 | DD Package proven without AWS | Image that cannot answer | 5a.3, 5a.6, 5a.9 |
| 41 | DD Health check | Valid data | 5a.3, 5a.4 |
| 42 | DD Health check | Damaged data | 5a.3, 5a.4 |
| 43 | DD Limited public endpoint | Deployment definition | 5b.2, 5b.5 |
| 44 | DD Least-privilege roles | Role permissions | 5b.3, 5b.4, 5b.5 (Z.2) |
| 45 | DD Least-privilege roles | Workflow outside the protected environment (manual) | FD.10 |
| 46 | DD Least-privilege roles | No stored key (manual) | FD.11 |
| 47 | DD Cost guard before any resource | Alert first (manual) | 0.1, 0.2, 0.7, FD.3 |
| 48 | DD Cost guard before any resource | Abandoned path (manual) | FD.14 (Z.1, G.7) |
| 49 | DD Verified deployment | Another version answers | 5a.6, 5b.6, 5b.7 |
| 50 | DD Verified deployment | Public URL (manual) | FD.7, FD.13, FD.15 |
| 51 | DD Verified deployment | Measurements (manual) | FD.12 |
| 52 | DD Paths and gates | Gate not met (manual) | 0.3, 0.8, FD.8, FD.9 |
| 53 | DD Paths and gates | AWS not available | 2b.6, 4.7 |
| 54 | DD Static fallback | Same results | G.1, G.2 |
| 55 | DD Static fallback | Label of the static site | G.1, G.2 |
| 56 | DD True claims | S5 does not ship | REL.2, REL.3 |
| 57 | DD True claims | Cut services | 1.8, 1.9, REL.3 |
| 58 | DD True claims | Material outside the repository (manual) | 4.15, REL.9 |
| 59 | DA Input limits | Small PDF with too much text | correction of S3b (see `apply-progress.md`) |

GATE, SHIP, merge and release tasks trace to the Conventions section of `AGENTS.md`.
