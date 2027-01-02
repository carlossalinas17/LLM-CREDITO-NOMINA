# Apply Progress: m3-api-deploy

Mode: Strict TDD. Delivery: one pull request per slice into `develop`; each slice branch is cut from the updated `develop`. Budget: 400 changed production lines per pull request, counted as "Conventions" of `tasks.md` defines.

## Status by slice

| Slice | Tasks done | Open | Branch |
|---|---|---|---|
| S5-0 | 0.1 to 0.4 | 0.5, 0.6 (user): commit and PR, merge. 0.7, 0.8 (user): budget stack and gate 1, by the end of 2026-12-31 | `feat/m3-api-deploy-planning` (over `ecb9396`), not committed |
| S1 | 1.1 to 1.10 | 1.11 (user): commit and PR, review, squash-merge | `feat/s1-composition-root` (over `d3f180c`, the planning PR #35 in `develop`), not committed |
| S2a | 2a.1 to 2a.7 | 2a.8 (user): commit and PR, review, squash-merge | `feat/s2a-receipt-results` (over `7f1047b`, S1 merged as #36), not committed |
| S2b | 2b.1 to 2b.12 | 2b.13 (user): commit and PR, review, squash-merge | `feat/s2b-sample-routes` (over `22ddf72`, S2a merged as #38), not committed |
| S2c | 2c.1 to 2c.11 | 2c.12 (user): commit and PR, review, squash-merge | `feat/s2c-local-upload` (over `3629c94`, S2b merged as #39), not committed |
| S3 part A | 3.1 to 3.6 | (user): commit and PR of its own, review, squash-merge | `feat/s3a-call-cap` (over `0e71a44`, S2c merged as #40), not committed |
| S3 part B | 3.7 to 3.18 | 3.19 (user): commit and PR, review, squash-merge | `feat/s3b-policy-and-live` (over `8a864ec`, part A merged as #41), pushed as `17f7682`; the correction below is staged, not committed |
| S4 | 4.1 to 4.8 | 4.9 (user): commit and PR with `size:exception`, review, squash-merge. 4.10 to 4.15 (user): manual checks and video | `feat/s4-demo-page` (over `d08451d`, S3 part B merged as #42), staged with its correction, not committed |
| S5a | 5a.1 to 5a.10 | 5a.11: the job `image` on the pull request. 5a.12 (user): commit and PR with `size:exception`, review, squash-merge | `feat/s5a-container-image` (over `cca0ca7`, S4 merged as #43), staged with its correction, not committed |
| S5b | 5b.1 to 5b.9, and its one bounded correction | 5b.10 (user): commit and PR, review, squash-merge | `feat/s5b-lambda-deploy` (over `8967a75`), not committed |
| Release | None | All | Not started |

## S5-0: TDD Cycle Evidence

Baseline before any change: 1263 passed, 100% coverage of `app/core` (reported at launch, not run again).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 0.1, 0.2 | `tests/unit/infra/test_budget_template.py` | Unit | N/A (new) | `6 errors in 0.77s`: `FileNotFoundError` on `infra/budget.yaml` | `6 passed in 0.08s` | 10 temporary changes of the template, each one caught, then restored: amount, currency, period, budget type, forecast instead of actual (with `ACTUAL` left in a comment), threshold, address written in the file, default address, a second resource, a 12-digit number | None needed |
| 0.3 | None | N/A | N/A (new) | Not applicable: a document with no behavior; compared with the table of "Paths and gates" | N/A | N/A | N/A |
| 0.4 | All | All | N/A | N/A | 1269 passed | N/A | N/A |

6 unit tests added. No mocks.

## S5-0: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/infra --no-cov -q`: exit 0, 6 passed |
| Runtime harness | N/A here: the only runtime is CloudFormation, and creating the stack is task 0.7 (user). The file was parsed once with PyYAML, outside the project environment, and has the expected structure. AWS has not validated it |
| Rollback boundary | Delete `infra/budget.yaml`, `tests/unit/infra/` and `gates.md`. Nothing else depends on them |

## S5-0: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 25 packages checked |
| `uv run ruff format --check .` | Exit 0, 143 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 143 source files |
| `uv run pytest` | Exit 0, 1269 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, 30 receipts and 20 questions, `README.md` up to date |

## S5-0: Size

`infra/budget.yaml` 28 lines and `gates.md` 47: 75 lines, over the forecast of about 30. The four ticked boxes of `tasks.md` and this record are not in that number, nor are the planning documents already committed in `ecb9396`.

## S5-0: Decisions and open points

- The design does not give a threshold. The template uses 100% of the budget, `GREATER_THAN`: the alert is sent when the actual cost of the month passes USD 1.
- AWS Budgets subtracts credits from the cost by default. If the account has promotional credits, the alert stays silent until they run out. Check it in the console in task 0.7. Setting `CostTypes.IncludeCredit: false` would change that; it is not in the design, so it was not added.

## S1: TDD Cycle Evidence

Baseline before any change (1.1): the whole gate passed on `d3f180c`, 1269 passed and 100% coverage of `app/core`. The results block had SHA-256 `9e0f36e57dc5...`, the same as at `7b735c8`, and `git diff --stat 7b735c8 HEAD -- data/synthetic/recordings README.md` was empty.

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 1.2 | `tests/architecture/test_app_imports.py` | Architecture | N/A (new) | `1 failed, 6 passed`: `app/composition.py` did not exist. After the bare `git mv`, `1 failed, 6 passed` again, because it imported `eval.policy_questions` | 7 passed | 5 canary imports and 1 accepted source; an `eval` import added to the module was caught | None needed |
| 1.3 to 1.5 | `tests/unit/test_composition.py` | Unit | 1269 passed | `ImportError: cannot import name 'composition' from 'app'` | `47 passed in 0.98s`, with the architecture tests | A clean receipt with a loan and an altered one; both bare builders with a stub client; a provider without a writer. Temporary changes caught: no rules, guard ignored, wrong data directory | Docstring shortened |
| 1.6 | `tests/unit/test_labels.py` | Unit | `test_table.py` green | `ModuleNotFoundError: No module named 'app.labels'` | `72 passed`, with the table and architecture tests | A missing label and a repeated one were caught | Docstring made exact |
| 1.7 | The five files of the task | Unit | 1269 passed | `18 failed, 499 passed` with the old patch targets, because the patch no longer reached the builder | `564 passed` | N/A: only targets changed, no assertion | None needed |
| 1.8, 1.9 | `tests/unit/evaluation/test_readme_statements.py` | Unit | 12 passed | `2 failed, 19 passed`: S3 and DynamoDB were not next steps | `21 passed in 0.46s` | 4 false claims that the checker must find and 1 denial it must accept; a false claim written in the README was caught | None needed |

48 tests added: 7 architecture, 30 composition, 2 labels, 9 README. The only stand-ins are the stub client and the fake extractor that existed. Every temporary change was restored.

## S1: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/evaluation tests/integration tests/contract tests/architecture tests/unit/test_composition.py --no-cov -q`: exit 0, 564 passed, 17 deselected (before the labels and the README tests, which ran on their own) |
| Runtime harness | `uv run python -m eval run --check`: exit 0, 30 receipts and 20 questions, `README.md` up to date |
| Rollback boundary | `app/composition.py`, `app/labels.py`, `eval/wiring.py`, the edits of `app/settings.py`, `eval/corpus/build.py`, `eval/policy_questions.py`, `eval/runner.py` and `eval/table.py`, the patch targets and the new tests; the three documents can be reverted apart, with the README tests |

## S1: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 25 packages checked |
| `uv run ruff format --check .` | Exit 0, 148 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 148 source files |
| `uv run pytest` | Exit 0, 1317 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat 7b735c8 -- data/synthetic/recordings` | Empty; the four files have the same blob ids as at `7b735c8` |
| Results block of `README.md` | `cmp` with the block at `7b735c8`: identical, after the line endings of the Windows checkout are normalized |

## S1: Size

292 changed production lines with the rule of `tasks.md`, over the forecast of 230-280 and under 400:

- 233 of code: 87 edited lines in the renamed `app/composition.py`, 82 in the new thin `eval/wiring.py`, 64 in the other six files;
- 59 of documents: 42 in `AGENTS.md`, 11 in `README.md`, 6 in `openspec/config.yaml`.

**The rename is not shown by a plain diff.** `eval/wiring.py` still exists, so `git diff -M`, and with it the pull request, shows 576 changed lines (324 added, 252 deleted). The rationale of D1, that a rename shows only the changed lines, does not hold here. `git diff -C` shows the module as a copy with its 87 edited lines (439 in total).

## S1: Decisions and open points

- `eval/wiring.py` keeps one `import ... as ...` line per moved name, because ruff puts each one in its own statement.
- A test that replaces a moved builder has to patch `app.composition`: patching the re-export in `eval.wiring` has no effect. The docstring of `eval/wiring.py` says so.
- The README checker takes any "no" in a sentence as a denial, so a person still reads those sentences.
- The Milestone 3 row of `AGENTS.md` still says "API and Textract, deployed on AWS": its amendment belongs to the release.
- The layout of `AGENTS.md` does not list `app/composition.py` or `app/labels.py`: no S1 row of the proposal covers it.

## S2a: TDD Cycle Evidence

Baseline: 1317 passed on `7f1047b` (reported at launch, not run again). Safety net run before the first change: 96 passed (labels, composition, table, reader contract, PDF text, architecture).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 2a.1, 2a.2 | `tests/unit/test_labels.py`, `tests/unit/test_settings.py` | Unit | 96 passed | `2 errors in 0.57s`: `ImportError: cannot import name 'DEMO_SAMPLES' from 'app.settings'` | `60 passed`, with the table and architecture tests | One case per group of labels (6); the two origin texts of the spec; the samples against the corpus; the limits against the spec. A label removed was caught | None needed |
| 2a.3, 2a.4 | `tests/unit/api/test_presenters.py` | Unit, over real analyses | N/A (new) | `1 error in 0.28s`: `ModuleNotFoundError: No module named 'app.api'` | `7 passed in 0.74s` | In 2a.5 | None needed |
| 2a.5 | `tests/unit/api/test_presenters.py` | Unit, over real analyses | 7 passed | `7 failed, 11 passed`: `'accepted' != 'absent'`, `'recorded' != 'not_called'`, `KeyError: 'model'` | `18 passed in 0.68s` | 11 cases added: absent, blank, extraordinary, unread document in two origins, both origins, rejected reply, unreadable XML, a repeated reason, two reasons in one field. The 4 that passed at once cover code already written in 2a.4 | None needed |
| 2a.6 | `tests/unit/infrastructure/test_pdf_text_reader_lock.py` | Unit, with the real PDFium | 14 passed (contract and PDF text) | `2 failed in 0.56s`: `assert (8, 0) == (1, 0)`, 8 documents open at once | `16 passed in 0.86s`, with the contract and PDF text tests | Readable files, and unreadable ones mixed in, which must release the lock. A lock per call was caught | None needed |

28 tests added: 18 presenters, 6 labels, 2 settings, 2 lock. The only stand-ins are the `FakeExtractor` that existed and a counting subclass of the real PDFium document. Six of seven temporary changes were caught at once; the seventh (field reasons listed as receipt reasons) was not, so the test of the altered net pay now checks `receipt_reasons`, and it is caught. Every change was restored.

## S2a: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api tests/unit/test_labels.py tests/unit/infrastructure/test_pdf_text_reader_lock.py --no-cov -q`: 28 passed |
| Runtime harness | N/A: no route exists until S2b. `eval run --check` runs the changed reader over the 30 receipts: exit 0 |
| Rollback boundary | `app/api/`, the additions to `app/labels.py` and `app/settings.py`, the lock in `pdf_text_reader.py`, and their tests. Nothing else uses them yet |

## S2a: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 25 packages checked |
| `uv run ruff format --check .` | Exit 0, 154 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 154 source files |
| `uv run pytest` | Exit 0, 1345 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |

## S2a: Size

311 changed production lines, over the forecast of 200-230 and under 400: `presenters.py` 114, `schemas.py` 101, `labels.py` 56, `settings.py` 33, `pdf_text_reader.py` 7. The ticked boxes of `tasks.md` and this record are not in that number.

## S2a: Decisions and open points

- `Mode` and the new `Origin` are in `app/settings.py`. The design puts `Mode` in `app/api/config.py` (S2b), but `app/labels.py` needs both now, and the evaluation imports that file: it must not depend on `app/api`. S2b imports `Mode` from the settings.
- A field in review also carries the reason that concerns the whole receipt when that reason voids it (unreadable document, rejected reply), so no field in review is without a reason.
- `reasons` does not say which line of a list failed: the design gives only `code` and `message`.
- Labels of error codes come with `errors.py` in S2b.
- The six ids of `DEMO_SAMPLES` are the candidates of D17. Here they were checked against the generated corpus, with perfect extractions, not against the recordings: S2b does that.

## S2b: TDD Cycle Evidence

Baseline: 1345 passed on `22ddf72` (reported at launch, not run again). Versions added (2b.1): `fastapi` 0.170.8, `uvicorn` 0.58.0, `python-multipart` 0.0.37 and, in `dev`, `httpx` 0.29.0. All four have type information: strict mypy passes with no stub, plugin or override. They bring `starlette` 1.11.2, `opentelemetry-api` 1.46.2, `anyio`, `h11`, `httpcore`, `click` and four small packages.

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 2b.1 | None | N/A | `uv sync --locked` | Not applicable: dependencies, no behavior | `uv sync --locked`: exit 0 | N/A | N/A |
| 2b.2, 2b.3 | `tests/unit/api/test_errors.py`, `tests/unit/test_labels.py` | HTTP in process | In the new file | `2 errors in 1.27s`: `ModuleNotFoundError: No module named 'app.api.errors'` | `24 passed in 1.00s` | 5 codes; 6 invalid bodies, one of them not UTF-8, which the framework answers with 400; 404; 405 with its `Allow`. Without the handlers: `8 failed, 7 passed`, with the RFC in the body | None needed |
| 2b.4, 2b.5 | `tests/unit/api/test_unexpected_error.py` | HTTP in process | N/A (new) | `ModuleNotFoundError: No module named 'app.api.app'` | `7 passed`, and 2 that waited for the sample route until 2b.8 | A matched route, a 405, an unknown path, a word sent as the method, an error after the response started. 5 broken versions caught | None needed |
| 2b.6 to 2b.8 | `tests/unit/api/test_sample_routes.py`, `tests/unit/test_settings.py`, `tests/architecture/test_app_imports.py` | HTTP in process | 17 passed (architecture) | With an app without routes, 34 failed in the three new API files, some of them because of a defect of the `logs` fixture that was then fixed: `assert 404 == 200`, `not_found != unknown_item`, `/docs` answered 200. `ImportError: SAMPLES_WITH_XML` | `97 passed in 3.64s`, with the architecture, labels and settings tests | Six samples; three modes; four ids that are not listed, two of which name a file of the corpus; four questions in a URL; a damaged PDF. 7 broken versions caught, two of them a call to another machine | Import checker of the architecture test split in functions |
| 2b.8 (telemetry) | `tests/unit/api/test_unexpected_error.py` | HTTP in process | 9 passed | `assert 2 == 1`: the framework asked for a tracer | `10 passed in 1.66s` | A plain app is the control | None needed |
| 2b.9 | `tests/unit/api/test_concurrency.py` | HTTP in process | N/A (new) | `KeyError: 'document_id'`, in the run without routes | Passed with the routes of 2b.8; no other code was needed | State shared between requests was caught | None needed |
| 2b.10 | `tests/unit/infrastructure/test_in_memory_audit_log.py` | Unit | Tests that use the log green | `2 failed`: `unexpected keyword argument 'max_entries'`, and 1,001 entries kept | `29 passed in 0.81s`, with the redaction and use case tests | An explicit limit and the default | None needed |
| 2b.11 | `tests/unit/api/test_unexpected_error.py` | Real server on loopback | N/A | With an app without routes, 404 instead of 500 | Passed; removing the middleware was caught | A control without the middleware, below | None needed |

55 tests added: 15 errors, 24 sample routes, 10 unexpected error, 2 audit log, 1 concurrency, 1 labels, 1 settings, 1 architecture. Stand-ins: an extractor that fails and a tracer provider that counts. Every temporary change was restored.

## S2b: CHECK of D9 (2b.11): confirmed

With `uvicorn` 0.58.0 and `starlette` 1.11.2, on 127.0.0.1 and a free port:

- With the middleware and the access log off, an analysis that raises with the RFC in its message gives the generic 500. The output of the server has neither the RFC, nor the message, nor a traceback, nor the question sent in the URL.
- Control: with a handler of `Exception` alone, the same kind of error is printed with its message, and the access log prints the question of the URL. Both parts of D9 are needed.

## S2b: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api tests/unit/infrastructure/test_in_memory_audit_log.py tests/unit/test_labels.py tests/unit/test_settings.py tests/architecture --no-cov -q`: exit 0, 100 passed |
| Runtime harness | The loopback server of 2b.11, started and stopped inside three tests, in a daemon thread. There is no entry point until S2c |
| Rollback boundary | `app/api/app.py`, `errors.py`, `service.py`, the catalog in `presenters.py` and `schemas.py`, `ErrorCode`, `ERROR_LABELS`, `SAMPLES_WITH_XML`, the limit of the audit log, the four dependencies and their tests |

## S2b: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 164 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 164 source files |
| `uv run pytest` | Exit 0, 1400 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |

The corpus was not generated in this checkout when the tests ran, as in CI.

## S2b: Size

276 changed production lines, over the forecast of 190-220 and under 400: `app.py` 92, `errors.py` 52, `service.py` 35, `presenters.py` 34, `schemas.py` 25, `settings.py` 13, `labels.py` 11, `in_memory_audit_log.py` 10, `pyproject.toml` 4.

## S2b: Decisions and open points

- The six samples of D17 give the expected results with the committed recordings. None was replaced.
- `app/api/config.py` was not created: `Mode` is in the settings, and nothing reads a configuration until S2c.
- `ErrorCode` is in `app/settings.py`, for the same reason as `Mode` and `Origin`: the labels need it, and the evaluation imports them. Each slice adds the codes that it uses.
- The tests use `httpx` directly, not the test client of Starlette: that one now asks for `httpx2` and warns that `httpx` is deprecated.
- Not in the design: the telemetry of FastAPI is turned off. This version would send the URL with its query, and the error with its message, to a collector configured by the environment or by another package.
- Not in the design: redirects of a final slash are off, because the redirect repeats the URL; the documentation pages are off; a method that is not a standard one is logged as `unknown`, because it is free text.
- A sample without a recording would be `internal_error`, not `no_recording`: that code comes with the upload.
- For S2c: the request line is logged at `INFO`, so the entry point has to configure logging, or nothing is shown. `uvicorn` has to start with `access_log=False`.
- For S2c: this version of FastAPI has a `max_body_size` option, for the app and for a route. Check it before writing the middleware of D10.
- The catalog has no `questions` until S3. In a local mode it already says that upload and free text are offered, but no entry point starts a local mode before S2c, and free text has no route until S3.

## S2c: TDD Cycle Evidence

Baseline: 1401 passed on `3629c94` (reported at launch, not run again). Safety net run before the first change: 150 passed (API, labels, settings, PDF lock, contracts, architecture).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 2c.1, 2c.2 | `tests/unit/api/test_config.py` | Unit | N/A (new) | `ModuleNotFoundError: No module named 'app.api.__main__'` | `16 passed in 0.71s` | Three names of this machine; five other addresses, the empty one included; four starts; an environment that notes each variable read | None needed |
| 2c.2 (log) | `tests/unit/api/test_entry_point.py` | Real command in its own process | 16 passed | `assert 0 == 1`: no request line in the output. Later, with a broken form: `'invalid character' is contained here`, a warning of the form parser | `17 passed in 2.08s`, then `18 passed in 3.93s` | A question in the URL; a file name with the RFC; a broken form | Log set up in its own function |
| 2c.3 to 2c.5 | `tests/unit/api/test_limits.py`, `test_errors.py` | HTTP in process | 150 passed | `ModuleNotFoundError: No module named 'app.api.limits'` | `102 passed in 4.28s`, with the API and labels tests | Exact limit and one byte more on both kinds of route; no length, a false low one and a false high one; the option of the framework as control | None needed |
| 2c.6 | `tests/unit/infrastructure/test_pdf_page_count.py`, `test_pdf_text_reader_lock.py` | Unit, with the real PDFium | In the 150 | `ImportError: cannot import name 'page_count'`; then, without the lock, `1 failed, 10 passed` | `61 passed in 2.47s`, with the contracts | 1, 5 and 6 pages; empty, text, image, cut and locked files; 8 threads | None needed |
| 2c.7 to 2c.10 | `tests/unit/api/test_upload.py`, `test_errors.py` | HTTP in process | 102 passed | `35 failed, 15 passed`: `assert 404 == 200`, `assert (404, ...) == (409, ...)`, `assert 404 == 403`, `assert 404 == 413` | `141 passed in 5.59s`, with the API and labels tests, after a correction of the test itself (the body of the request was not read) | Another failure stays `internal_error`; the empty XML input of a browser. Both passed at once, over code already written | `UnknownItem` replaced by `RequestRefused(code)`: one exception and one handler |

76 tests added: 35 upload, 16 configuration, 8 page count, 7 limits, 7 errors, 2 entry point, 1 lock. Stand-ins: a patched `uvicorn.run`, an extractor that fails, and subclasses that count over the real temporary files and PDFium. 17 temporary changes of the code, all caught and restored.

## S2c: CHECK of D10 (2c.5): the middleware is needed

With `fastapi` 0.170.8, `starlette` 1.11.2 and `uvicorn` 0.58.0:

- The cap acts before the framework has the form. Of a form 20 times over the limit, the app received only up to the chunk that passed it, no more than the limit went to the temporary file, and the route did not run.
- `max_body_size` of FastAPI also counts received bytes and stops before the form is complete, but it is not enough. When the declared `Content-Length` is over the limit, it refuses without receiving anything, even if the body is small. The answer is then the plain text `Content Too Large`, without a code, in place of ours. Our request log also takes it as an unexpected error, and a route that reads no body runs before the 413.
- A control test keeps the first two facts. If it fails after an update, look at the option again.
- Limit of the middleware: it counts what the app reads. A route that reads no body, as those of the samples, answers normally to a large one, and its bytes are neither read nor stored.
- With the real server, `httpx` got the 413, or the 403 of the public demo, in 8 of 8 requests at each size up to 60 MB. A browser was not tried.

## S2c: CHECK of the temporary file (2c.9)

Over 1 MB the framework does open one temporary file on disk. It is closed, and gone from the directory, after a result, a file over its limit, a request over the cap and a refused request. The data directory is byte for byte the same.

## S2c: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api tests/unit/infrastructure/test_pdf_page_count.py tests/unit/infrastructure/test_pdf_text_reader_lock.py tests/unit/test_labels.py --no-cov -q`: exit 0, 155 passed |
| Runtime harness | `python -m app.api --local --port <free>`, with `nomina-004.pdf` rendered in a temporary directory: 200, origin `recorded` ("Respuesta grabada"), accepted, capacity 477,199 cents. Server stopped, port closed, no process left. With `--host 0.0.0.0`: exit 1 with the cause, and no server. No key in the environment |
| Rollback boundary | `app/api/__main__.py`, `config.py`, `limits.py`, the upload route and `_from_the_page` in `app.py`, `analyze_upload` in `service.py`, `page_count`, seven error codes with their labels, two limits in the settings, and their tests. `RequestRefused` replaces `UnknownItem` |

## S2c: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 172 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 172 source files |
| `uv run pytest` | Exit 0, 1477 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |

## S2c: Size

289 changed production lines before the correction below (308 after it), over the forecast of 180-210 and under 400: `__main__.py` 57, `service.py` 49, `app.py` 41, `limits.py` 36, `labels.py` 31, `config.py` 29, `errors.py` 26, `settings.py` 11, `pdf_text_reader.py` 9.

## S2c: Decisions and open points

- `demo_config(local, host)` has neither `live` nor `environment` yet: S3 adds both with the live mode (3.12, 3.13).
- Not in the design: `--port`, to run on a free port. The entry point shows only the log of the app and of the server, because the form parser logs characters of what was sent.
- In public mode the upload route declares no file, so the body is not read before the 403. In a local mode the check of D8 runs after the form is read, because the framework reads it first: a request of another site can use up to the cap in a temporary file, but it is never analyzed.
- The byte caps are in `app/settings.py`, because the message of `too_large` states them.
- For S3: `create_app` with `local_live` answers uploads in replay. No option starts that mode yet.
- For S3: the limits are checked in `analyze_upload`, before the use case, so the live pair can go after them.
- A browser sends an XML input that was left empty as a file without name or content. The framework takes it as no file, and a test keeps that.
- For S4: the page should check the sizes before it sends, because a browser may show a connection error instead of the 413.
- For the release (REL.3): `AGENTS.md` does not list `python -m app.api` among its commands yet.
- For S3 and S4: the demo needs the generated samples. `demo_service` raises `SamplesMissing` without them, so a test that builds the service uses the `data_dir` fixture, not the committed data.
- For S5a: `app/api/public.py` calls `demo_service` too. D19 asks for an app that answers 503, not for a process that stops, so it has to catch `SamplesMissing` and pass no service to `create_app`. The check looks only for the files; the self-check of D19 also reads them.

## S2c: Correction after the independent verification, 2026-12-30

Verdict of the verification: pass with notes. One bounded correction, four items. Safety net: 135 passed in `tests/unit/api`.

| Item | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| C1. A missing file of a sample stops the start: `demo_service` checks the files, and the entry point prints the command to run and exits 1 | `test_config.py`, `test_entry_point.py` | Unit, and the real command | 135 passed | `4 failed, 20 passed`: `assert 0 == 1` in `main`, and `Failed: it listened` in the real command | `163 passed`, with the API and architecture tests | One PDF, the XML of `nomina-030`, the whole corpus; public and local | `test_limits.py` uses the generated samples |
| C2. `workers=1` | `test_entry_point.py` | Real command | 135 passed | `You must pass the application as an import string to enable 'reload' or 'workers'` with `WEB_CONCURRENCY=2` | `1 passed` | Single: one value is possible | None needed |
| C3. The sizes are checked before PDFium counts the pages. No production code changed | `test_upload.py` | HTTP in process | 135 passed | With the page count moved first, for a moment: `assert ('pdf_too_large', [5242881]) == ('pdf_too_large', [])`, `2 failed, 36 passed` | `3 passed` with the code as it was | PDF over its limit, XML over its limit, both on the limit | None needed |
| C4. The helper that starts a server has a deadline and always kills it | `test_entry_point.py` | Real processes | 2 passed | `2 failed, 2 passed in 24.32s`: it waited for the whole life of a silent process, and `poll()` was `None` after a failed stop | `4 passed in 6.09s` | A process that never listens; one that ignores the request to stop | `serving` split from `running` |

10 tests added: 7 in `test_entry_point.py` and `test_config.py`, 3 in `test_upload.py`. The tests of the real command run a temporary copy of `app/` beside generated samples, because this checkout and CI have no corpus when the tests run.

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api tests/architecture --no-cov -q`: 163 passed |
| Runtime harness | `python -m app.api`, with and without `--local`, in a temporary copy without the corpus: exit 1, the message on the error output, and a connection to its port refused |
| Rollback boundary | `SamplesMissing` and the check in `demo_service`, the `except` and `workers=1` in `__main__.py`, and their tests |

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 172 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 172 source files |
| `uv run pytest` | Exit 0, 1487 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |

Size of the slice: 308 changed production lines, under 400. The correction adds 17 in `service.py` and 2 in `__main__.py`.

## S2c: Known limits found by the independent verification

Recorded, not fixed:

- The framework deletes the temporary file of an upload just after it sends the response. With uploads of 3 MB, the file was still present in 1 of 20 cases when the client received its answer, and gone 0.3 s later.
- A request that the server cannot parse (for example, one with two `Host` headers) is answered by uvicorn before the app, with a plain 400 in English that repeats no input.
- A small PDF within the limits can make PDFium work for a long time while it holds the module lock: a file of 39 KB and one page took 17.6 s. It is reachable only in local modes.
- Routes that read no body are not capped: an oversized body sent to a sample route is not read and not refused.
- The verification ran on Windows only and did not use a real browser.

## S3 part A: TDD Cycle Evidence

The spend guard, in a pull request of its own because it is on the paid path. Baseline: 1487 passed on `0e71a44` (reported at launch, not run again). Safety net run before the first change: 723 passed (infrastructure, evaluation, contracts, composition).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 3.1, 3.3 (cap) | `tests/unit/infrastructure/test_spend_guard.py` | Unit | 723 passed | `ImportError: cannot import name 'CallCapReached'`; with the names and no check, `5 failed, 20 passed`: `DID NOT RAISE CallCapReached` | `25 passed in 1.01s` | 91 settled, 61 and 30, 91 unsettled, 92; the last call allowed; no cap; money first under the cap | Shorter message |
| 3.2, 3.3 (lock, re-read) | `tests/unit/infrastructure/test_spend_guard.py` | Unit, with two real threads | 25 passed | `12 failed, 26 passed`: `[(100, True)] == [(100, True), (20, True)]` (a paid call erased), `(91, 90) == (90, 'cap reached')`, `(90, 90) == (90, 'cap reached')` | `744 passed`, with the evaluation, contract and composition tests | One guard or two; two requests that both fit; a settlement and a read of `spent` during a reservation; an entry of another command, already settled or removed; a copy of the committed ledger | Checks in `_require_room` |
| 3.4, 3.5 | `tests/unit/evaluation/test_record_command.py` | Command, with stub clients | 53 passed | `8 failed, 53 passed`: `assert 0 == 1`, every command went past the cap | `129 passed in 8.33s`, with the guard and composition tests | Receipts with both providers, `policy` and `policy-trials`, on 90 and on 91 calls | Parameters as a plain list |

29 tests added: 21 guard, 8 commands. No existing test or assertion was changed. 12 temporary changes of the code, in a copy outside the repository, all caught: no lock in each of the three operations, a lock per guard, a read before the lock, a cap off by one, a cap that counts settled calls only, a settlement that does not compare, a reservation not written, a damaged ledger found late, a cap of 92, a cap not wired.

**How the interleaving is forced.** The guard asks for the time after its checks and before it writes. There the first thread stops, and goes on only when the second one has found the lock taken (a real lock that says so) or has finished because nothing made it wait. No result depends on time: the 10 second limits only stop a test that would never end. 30 runs in a row, no failure.

## S3 part A: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/infrastructure/test_spend_guard.py tests/unit/evaluation/test_record_command.py --no-cov -q`: exit 0, 99 passed |
| Runtime harness | `eval record` through its real `main`, with stub clients and a temporary ledger (the 8 tests above). Also two real processes on a temporary ledger, one after the other: both histories kept, cap of 5 respected. No paid call and no key |
| Rollback boundary | `spend_guard.py`, `MAX_LEDGER_CALLS` in `settings.py`, `spend_guard` in `composition.py`, `tests/ledger.py` and their tests. The format of the ledger did not change, and the ledger is never rolled back |

## S3 part A: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 173 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 173 source files |
| `uv run pytest` | Exit 0, 1516 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat -- data` | Empty; the ledger has the same SHA-256 as before the slice (`9974f7687fb9...`) |

## S3 part A: Size

94 changed production lines before the correction below (126 after it): `spend_guard.py` 79, `composition.py` 11, `settings.py` 4.

## S3 part A: Decisions and open points

- One lock for the process, not one per guard: D14 does not say which. Two guards in the app can then share the ledger and still respect the cap.
- When both limits are reached, the cap is the one reported.
- A settlement whose reservation is gone wrote nothing and raised nothing. That lost a paid call: see the correction below.
- **Not covered: two processes in the same instant** (accepted in D14 and in the spec). Between the read and the replacement of the file, a few milliseconds, the other process is not seen. Two processes that wrote without pause on Windows gave three results: one fails with `PermissionError`, an entry is lost, or the file is damaged, because both use the same `.tmp` name. The cap and the budget can then be passed by a call. A damaged ledger stops every run. If the failure is in the settlement, the call was paid, its worst case stays and its reply is lost.
- The previous code had the same window, and also erased every call that the other process had added since the start.
- New with the re-read: if the ledger is removed or reverted by hand (for example, `git checkout`) while the app runs, the calls already finished stop counting at once; a call in flight is added again when it is settled. The previous guard did not have this effect: it wrote its own history back at its next write. Commit the ledger after each paid run, and do not revert it.
- For part B: `CallCapReached` is a `SpendStopped`, so check it first when the errors are mapped. `tests/ledger.py` writes a temporary ledger with any number of calls.

## S3 part A: Correction after the independent verification, 2026-12-30

Verdict of the verification: pass with notes. One bounded correction, two items. Safety net: 38 passed in `test_spend_guard.py`.

| Item | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| C1. A paid call is in the ledger when `settle` returns | `tests/unit/infrastructure/test_spend_guard.py` | Unit | 38 passed | `10 failed, 36 passed`: `assert [100] == [100, 700]`, the sequence of the verifier. Then, with a guard for each call, `4 failed, 48 passed`: `assert [(700, True)] == [(700, True), (701, True)]` | `46 passed in 1.64s`, then `52 passed in 0.80s` | Ledger reverted, emptied, or with other calls in that place; over the cap; settled twice; two calls of the same instant, in both orders, with one guard or two | The check in `_is_settled` |
| C2. The write of `settle` is under the lock. No production code changed | `tests/unit/infrastructure/test_spend_guard.py` | Unit, with two real threads | 38 passed | With the write moved out of the lock, for a moment: `assert [100] == [100, 200]` and `assert [50, 100] == [50, 100, 200]`, `2 failed, 50 passed` | `52 passed` with the code restored | Reservation settled in place, and call added at the end | None needed |

**How a settled call is told from a missing one.** The guard remembers the place of each call. If that place holds the reservation, it is settled there. If it holds a settled entry with the same time, model and alert, the call is already settled and nothing is written, unless this process settled another call there: two calls of the same instant share those three values. In any other case the call is added at the end with its real cost, and the guard remembers the new place, so a second settlement does not count it twice. No other entry is touched. If in doubt, a call is counted twice, not lost.

**Existing test changed**, one: `test_a_settlement_leaves_an_entry_that_is_not_its_reservation`, now `test_a_settlement_leaves_an_entry_that_is_already_settled`. It keeps its case "already settled", with the same assertion. Its cases "removed" and "call of another command" expected no write; they are now in `test_a_paid_call_without_its_reservation_is_added_after_the_others`, which expects the paid call at the end.

14 tests more. 8 temporary changes of the code, all caught and restored: the write out of the lock, nothing written for a missing call, every second settlement added, no memory of who settled a place, the new place not remembered, two calls with one number, any settled entry taken as the call, the call inserted first. 30 runs in a row of the tests with threads, no failure.

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/infrastructure/test_spend_guard.py tests/unit/evaluation/test_record_command.py --no-cov -q`: 113 passed |
| Runtime harness | The guard of `0e71a44` and this one, without a cap, on temporary ledgers: 3,750 random reservations and settlements, each call settled once. Same bytes, same numbers and same messages at every step. No paid call and no key |
| Rollback boundary | `settle`, `_is_settled`, `_SETTLED`, the number given by `reserve`, and their tests |

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 173 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 173 source files |
| `uv run pytest` | Exit 0, 1530 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat -- data`, also with `--cached` | Empty; the ledger has the same SHA-256 (`9974f7687fb9...`) |

Size of the slice: 126 changed production lines: `spend_guard.py` 111, `composition.py` 11, `settings.py` 4.

- D14 says that when the entry is no longer the reservation "the worst case stays". That holds for an entry already settled; when the reservation is gone, the call is now added. `design.md` was not edited.
- If a change by hand moves a reservation to another place, its worst case stays and its real cost is added: the call counts twice, on the safe side.

## S3 part A: Found by the independent verification

Recorded, not fixed:

- `settle` reads the ledger again, so it can now raise after the provider was paid, when the file is damaged or locked by another process (`ValidationError`, or `PermissionError` on Windows). The paid reply is then lost, and the worst case normally stays. Part B must treat an exception from `settle` as "paid, reply lost".
- Two overlapping processes, measured by the verifier on Windows with 8 pairs:

| Measure | Old code | New code |
|---|---|---|
| Calls paid | 633 | 623 |
| Calls in the ledger | 322 | 619 |
| `PermissionError` in `reserve` | 7 | 17 |
| `PermissionError` in `settle` | 1 | 7 |

  A damaged file was not reproduced.
- The lock is not re-entrant: a `now` hook that reads `spent` would wait forever. No production code does that.

## S3 part B: TDD Cycle Evidence

Questions and live mode. Baseline: 1530 passed on `8a864ec` (reported at launch, not run again). Safety net run before the first change: 205 passed (API, labels, settings, architecture, composition).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 3.7, 3.8 | `tests/unit/api/test_policy_presenters.py` | Unit, over the real policy, retrieval and checks | 205 passed | `ImportError: cannot import name 'present_answer' from 'app.api.presenters'` | `25 passed in 0.63s`, with the receipt presenters | One and two citations; null answer; a recording built by the test; both origins; nothing retrieved | `_origin` and `_model` shared with the receipts |
| 3.9, 3.10 | `tests/unit/api/test_question_routes.py`, `test_sample_routes.py`, `test_errors.py` | HTTP in process | 205 passed | `37 failed, 44 passed`: `KeyError: 'questions'`, `assert (404, 'not_found') == (403, 'forbidden_request')`, `404 != 409`, `404 != 422`. After the routes, `2 failed, 195 passed`: half a character was accepted (`409 != 422`), and a test that built the service by hand | `216 passed in 21.47s`, with the labels and architecture tests | 20 questions in 3 modes; 5 ids; 8 invalid bodies; 300 and 301 characters of one and two bytes; no vector, and a vector without a recording; another failure stays `internal_error` | `UseCases` groups the two use cases |
| 3.11 | None | N/A | N/A | Not applicable: a check | See below | N/A | N/A |
| 3.12, 3.13 | `tests/unit/api/test_config.py`, `tests/unit/evaluation/test_record_command.py` | Unit, with a replaced package of the provider | 205 passed | `31 failed, 9 passed`: `TypeError: demo_config() got an unexpected keyword argument 'live'`, `SystemExit: 2` | `62 passed in 9.16s` in the commands, after one stub that returned no client was corrected; the configuration tests passed in the run before it | Three kinds of credential and none; no package; an error that repeats the key; a damaged ledger; each confirmation missing | None needed |
| 3.14 to 3.17 | `tests/unit/api/test_live_routes.py` | HTTP in process, with stubs and a copy of the data | In the run above | `19 failed, 6 passed`: `{'code': 'recorded'} != {'code': 'live'}`, `409 == 429`, `409 == 502`, `409 == 503`, `200 == 502`. The 6 that passed are about calls that must not be made | `268 passed in 25.90s`, with the API, labels and architecture tests | A receipt and a question in each failure; a question that is new and one that is recorded | Who answers is chosen once, when the service is built |
| 3.13 (log) | `tests/unit/api/test_entry_point.py` | Real command, with a module of the test in place of the package | In the run above | With the log set up after the client, for a moment: `assert None`, no line in our format, because the log of the package was the one in use | `242 passed in 35.95s`, all of `tests/unit/api` | Single: one order is possible | None needed |

98 tests added. 21 temporary changes of the code, all caught and restored. Existing tests changed: the catalog now has `questions`; two tests replace the replay extractor in place of building the service by hand; one stub of the package returns a client. No other assertion changed.

## S3 part B: CHECK of the listed questions (3.11)

**No listed question is withheld.** With the committed recordings, 11 of the 20 are answered (Q01 to Q07, Q09 to Q12) and 9 are "not in the policy" (Q08, Q13 to Q20). The page has no example of a withheld answer: that outcome is only in the tests, with a recording that they build. Q08, Q13 and Q14 do have an answer in the policy, and the recorded reply did not find it: the README already counts them.

## S3 part B: What happens when `settle` raises

The provider was paid and the reply is lost. The use case reduces the error to its type and logs `question <hash> failed: PermissionError`; the service gives `live_call_failed` (502), whose message says that the call may have been charged. It is never an outcome, never the recorded reply, and never an unexpected error. Two causes are tested, for a receipt and for a question:

- the ledger cannot be written (`PermissionError`): the reservation stays, not settled, at its worst case;
- the ledger is damaged during the call (`ValidationError`): the next request makes no call, because a damaged ledger stops it. It also gets `live_call_failed`, although it was not charged.

## S3 part B: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api --no-cov -q`: 242 passed |
| Runtime harness | `python -m app.api --local --port <free>` in a temporary copy with generated samples and no key: 20 questions listed; Q01 gives 200, `recorded` ("Respuesta grabada"), answered with clause 8, and the quote is in the text of the clause; a new question gives 409 `no_recording`. Its log has hashes, codes and counts only. Server stopped, port closed, no process left. `--live` alone and `--local --live` without `NOMINA_ALLOW_SPEND`: exit 1 with the cause, and no server |
| Live mode | Only with stubs and temporary ledgers. No paid call and no key |
| Rollback boundary | The question routes, `present_answer`, `UseCases` and the live pair in `service.py`, `--live`, six error codes with their labels, `CredentialsMissing`, and their tests |

## S3 part B: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 177 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 177 source files |
| `uv run pytest` | Exit 0, 1628 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat -- data`, also with `--cached` | Empty; the ledger has the same SHA-256 (`9974f7687fb9...`) |

## S3 part B: Size

345 changed production lines, under 400: `service.py` 119, `presenters.py` 64, `schemas.py` 44, `__main__.py` 33, `config.py` 22, `labels.py` 22, `app.py` 20, `composition.py` 9, `errors.py` 6, `settings.py` 6. With part A, S3 has 471, against a forecast of 220-260 for the whole slice.

## S3 part B: Decisions and open points

- **The package of the provider accepts to have no key.** Read in the source of version 2.25.0, the locked one: it is built without credentials and fails in each call, after the guard has counted it. `anthropic_client` now refuses, so a missing key stops the start. It is the builder of `eval record` too, which now stops before it counts a call.
- **The log of the app is set up before the client.** With `ANTHROPIC_LOG=debug`, the package sets up its own log and writes whole requests to it, with the question.
- The error type is mapped to its code in `service.py`, not in `errors.py` as 3.17 says: `errors.py` has the web framework, and the service must not. The types are compared by their exact name, so `CallCapReached` and `SpendStopped` cannot be confused.
- The outcome of a question has no label: the message of the core is what the viewer reads, and an answer has none. S4 needs a heading for each outcome.
- The reason of a withheld answer is not shown: the design gives only the message.
- `questions.json` is read by the service, with the id and the text only. What is expected of each question is not sent.
- A question is sent and counted as it was written, with its spaces. In replay it must be the same as the listed one, character for character.
- Half of a character, which JSON can hold, is `invalid_request`: the embedding model and the provider cannot read it.
- Any error while the demo starts now ends in one line and exit 1. Only the messages written for it are shown; for any other, the type.
- The embedding model is loaded with the first new question, so a live demo without it starts, and says so when it is asked. Two first questions at the same time would load it twice.
- **Known limit, fixed by the correction below**: the ledger uses the price of prompts of up to 100,000 tokens. A PDF within 5 MB and 5 pages can hold more text than that, and the call would then cost more than what the ledger says. It is reachable only in live mode, with a document made for it. No limit on the text is in the spec.
- Not checked: a real client, the real embedding model in live mode, and a browser.
- For S4: the page needs `questions` of the catalog, and the header `X-Requested-With: nomina-demo` in both local routes.

## S3 part B: Correction after the independent verification, 2026-12-30

Verdict of the verification of `17f7682`: pass with notes. This is the one bounded correction of S3b, with three items. Safety net: 351 passed (API, guard, call, composition, labels, settings).

| Item | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| C1. A call estimated at more than 100,000 input tokens is refused before it is counted (`input_too_long`, 422) | `test_spend_guard.py`, `test_composition.py`, `test_live_routes.py`, `test_errors.py` | Unit, and HTTP in process | 351 passed | `ImportError: cannot import name 'InputTooLong'`; `assert 200 == 422`, the small PDF made its call; `KeyError: 'code'`; no `input_too_long` in the statuses | `650 passed in 48.19s`, with the infrastructure and architecture tests | The limit and one token more; a PDF under 4,000 bytes with 5 pages and about 100,000 characters; a receipt and a question with a lowered limit | None needed |
| C2. A question without a visible character is refused as empty | `test_question_routes.py`, `test_live_routes.py` | HTTP in process | 351 passed | 9 cases failed: `(409, no_recording) == (422, question_length)`, and the live one went past the check | In the run above | U+200B, U+FEFF, U+3164, NUL, the other Hangul fillers, U+2800, marks alone, several together; four questions with one visible character are still accepted | None needed |
| C3. A question is sent exactly as it was written. No production code changed | `test_live_routes.py` | HTTP in process | 351 passed | It passed at once: that was already the behavior. With `question.strip()` in the forwarded value, for a moment, it fails | `3 passed` with the code as it was | Spaces and line ends around it; invisible characters around it; a decomposed accent and `\r\n` inside. The provider and the embedding model | None needed |

23 tests added. No existing assertion changed, except the table of statuses, which has the new code. 9 temporary changes of the code, all caught and restored: the forwarded question stripped, the limit off by one, not wired or doubled, the error not mapped, marks or fillers taken as visible, only `strip()`, every character required to be visible.

**Where the limit is, and why.** In `SpendGuard.reserve`, before the ledger is read. Both adapters of the app get there through `paid_call`, which makes the estimate, so one check covers receipts and questions, and `eval record` and the Bedrock adapter too. `_check_limits` sees only the bytes of an upload: it has no estimate and never sees a question. The number is `MAX_PRICED_INPUT_TOKENS` in `app/settings.py`, beside the prices; before, it was only in a comment there. The message and `spend_guard` in `composition.py` read it from there.

- The estimate counts the characters of the whole request in JSON, and 2,000 tokens more, so it is well over the real number. A document can be refused with fewer than 100,000 real tokens, and a letter with an accent counts as 6. The recorded receipts had at most 2,694 input tokens.
- In `eval record`, the new error is a `SpendStopped`, so it stops the run, as the cap and the budget do.
- In local replay the limit does not apply: no call is made, and the answer is still `no_recording`.
- Marks without a letter, and characters without an assigned meaning in Unicode, do not count as visible.
- The spec has a new row, a sentence and one scenario in "Input limits" ("Small PDF with too much text"). The coverage table of `tasks.md` has it as scenario 59, added last by the parent after the correction.

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api tests/unit/infrastructure/test_spend_guard.py tests/unit/test_composition.py --no-cov -q`: 347 passed |
| Runtime harness | The routes over HTTP in process, with a stub provider and a temporary ledger. No server was started for this correction. No paid call and no key |
| Rollback boundary | `InputTooLong` and `max_input_tokens` in `spend_guard.py`, `MAX_PRICED_INPUT_TOKENS`, `INPUT_TOO_LONG` with its label and status, `_has_visible_text` and `_BLANK` in `service.py`, the edit of the spec, and their tests |

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 177 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 177 source files |
| `uv run pytest` | Exit 0, 1651 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat -- data`, also with `--cached` | Empty |

Size of the correction: 43 changed production lines: `service.py` 14, `spend_guard.py` 11, `settings.py` 10, `labels.py` 5, `composition.py` 2, `errors.py` 1. S3 part B is now 384 (`git diff --shortstat 8a864ec -- app`), under 400.

## Known limits after the S3b verification

Recorded, not fixed:

- With the ledger locked by another process at `reserve`, the response is `live_call_failed`, whose message says that the call may have been charged, although no call was made (finding 3).
- A shown quote can differ from its clause in whitespace, because the check of the core ignores it. The page of S4 must not highlight a quote by exact match (finding 4).
- If the ledger is deleted while the app runs, the cap and the budget start again from zero, because `read_ledger` takes a missing file as empty (finding 5).

## S4: TDD Cycle Evidence

The page. One pull request with an accepted `size:exception`. Baseline: 1651 passed on `d08451d` (reported at launch, not run again). Safety net run before the first change: 310 passed (API, labels, tools, architecture).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 4.1 to 4.3 | `tests/unit/api/test_page.py` | HTTP in process | 310 passed | `31 failed, 6 passed`: `assert 404 == 200`, no content policy in any response. The 6 are about files that must not be served | `29 passed`, and 8 that waited for the script, the stylesheet and a correction of the test itself (it refused any HTML comment, not only the marker); `37 passed` with them | Three modes; nine responses and the unexpected error for the policy; six other names under `/static/`; every code that comes without a label | None needed |
| 4.4 | `tests/unit/api/test_page_script.py` | The real script in Node, against a real server on loopback | `test_unexpected_error.py` green after its server helper moved to `tests/web.py` | With an empty script, `39 failed, 10 passed` (the 10 are that other file): `assert '' == 'Demo pública...'`, `ask-sample is disabled` | `39 passed in 25.92s` | Clean, altered and extraordinary receipts; answered and not in the policy; upload with and without XML, and an image; the 19 error codes; three answers that are not of the API; limits changed on the server; 8 amounts, from 0 to 123,456,789 cents | `goToOutcome` shared, after the check in a browser |
| 4.5 | `tests/unit/api/test_page.py` | HTTP in process | In the row above | `app.css` answered 500: the file did not exist | `76 passed in 28.06s`, with the script tests | N/A: a stylesheet. Looked at in a browser | Margin of the notices |
| 4.6 | `tests/unit/api/test_manual_live_app.py` | HTTP, with stubs and a copy of the data | In the 310; `test_live_routes.py` green after its stubs moved to `tests/live.py` | `ModuleNotFoundError: No module named 'tests.manual_live_app'` | `343 passed in 77.17s`, all of `tests/unit/api` | An amount, a name and a question with markup; the committed data unchanged; address, port and no file left | The copy of the data shared with `conftest.py` |
| 4.7 | `tests/unit/tools/test_ci_without_aws.py` | Unit | N/A (new) | With a checker that finds nothing, `12 failed, 2 passed` | `14 passed in 0.07s` | 12 forbidden lines and one accepted workflow | None needed |

23 temporary changes of the page, in a copy outside the repository: 22 caught at once. The other one (amounts under one peso) was not, so the test of the 8 amounts was added, and it is caught.

Existing tests changed: only where shared helpers live (`served` to `tests/web.py`, the two stubs to `tests/live.py`, the copy of the data to `tests/corpus.py`). No assertion changed.

## S4: How the script is tested

`tests/browser.mjs` runs the real `app.js` in Node over a small page that has only what the script uses, with real requests to a real server. It is test-only, has no dependency, and was not in the tasks. Without Node those tests are skipped, with the reason shown (since the correction below, they fail in CI). This machine has Node 24. The runner image of CI is expected to have Node, but that was not checked: look for skipped tests in the first run. It is not a browser: layout, focus and the content policy are only in the check below.

## S4: Load of the page (4.8), 2026-12-30

- `python -m app.api --port 0`, in a temporary copy with generated samples (this worktree has no corpus) and no key in the environment. `GET /`: 200, `text/html`, with the three notices and the sentence about the rules, and no input or text area. `/static/app.js` 200 `text/javascript`, `/static/app.css` 200 `text/css`, `/static/local-controls.html` 404. `/api/catalog`: public, 6 samples, 20 questions. `nomina-025`: "Respuesta grabada", capacity withheld. Every response with the content policy.
- The process was stopped, and a connection to its port was refused.
- Also with Edge 159, headless, on this machine, 1280 and 360 pixels wide, over the public demo and the launcher: no horizontal scroll; the result scrolls to its start; `$2,800.00` and "Respuesta en vivo"; the markup printed as its characters, with no image and no dialog; a PDF of 5 MB and one byte refused with no request sent; an inline script blocked by the policy; no exception. Both servers stopped, ports refused.
- This does not replace 4.10 to 4.13, which are of the user, on a real phone.

## S4: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api/test_page.py tests/unit/api/test_page_script.py tests/unit/api/test_manual_live_app.py tests/unit/tools/test_ci_without_aws.py --no-cov -q`: 103 passed |
| Runtime harness | The load of the page, above |
| Rollback boundary | `app/api/static/`, the two page routes, `_page` and the header in `app/api/app.py`, and the new tests. No other route, schema or label changed |

## S4: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked |
| `uv run ruff format --check .` | Exit 0, 184 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 184 source files |
| `uv run pytest` | Exit 0, 1754 passed, 17 deselected, none skipped, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat -- data`, also with `--cached` | Empty; the ledger has the same SHA-256 (`9974f7687fb9...`) |

## S4: Size

553 changed production lines, over the forecast of 370-420 and under the stop at 600: `app.css` 207, `app.js` 199, `index.html` 87, `app.py` 42, `local-controls.html` 18. The stylesheet is what passes the forecast (80-100 for it in the design): it has one declaration per line. It is also what A7 would cut.

## S4: Decisions and open points

- The page has one result area under both panels. A new result replaces the one before.
- D18 says that `app.js` holds no copy. The texts for a code that the API sends without a label (status, decision, outcome, capacity) are `data-` attributes of `index.html`, and a test compares them with the schemas.
- The limits of the files are those of the catalog. The catalog has no messages, so the server writes its own two (`pdf_too_large`, `xml_too_large`) in `local-controls.html` when it builds the page. No endpoint and no field was added.
- Only the size of the files is checked before sending. The pages, the length of a question and an empty question are answered by the server.
- `/static/` serves two names, not a directory: the other two HTML files are not public.
- No control has a `name` and there is no form, so a browser without the script cannot put a question in the URL.
- An answer without a `code` (a proxy, an HTML page) or no connection has one text of the page. The `Too Many Requests` of the HTTP API of S5b would be shown that way.
- A quote is shown beside the whole clause and is not highlighted, because it can differ from it in whitespace.
- The launcher answers only its own two receipts: any other PDF gives `live_call_failed`. It gives the same answer to every question, so one that does not retrieve clause 8 is shown as withheld. The banner says "llamadas reales" because the mode is the live one; no real call is made.
- The browser asks for `/favicon.ico` and gets a 404. There is no icon.
- The antivirus of this machine adds its own script to pages over HTTP and edits the policy header on the way to the browser. It is not in what the server sends, but it can be seen in the developer tools.
- For 4.10: on a phone, `python -m app.api --host 0.0.0.0` needs `python -m eval corpus` first, and the firewall of Windows may ask.
- For REL.3: `python -m app.api` and `python -m tests.manual_live_app` are not in the commands of `AGENTS.md` yet.

## S4: Correction after the independent verification, 2026-12-30

Verdict of the verification: pass with notes, nothing critical, high or medium. It tried 41 mutants: 29 killed, 12 survived. This is the one bounded correction of S4, with seven items. Safety net: 124 passed (page, script, launcher, `tests/unit/tools`).

| Item | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| K1. The two files of the page ignore `Range` | `test_page.py` | HTTP in process | 124 passed | 8 failed: 400 "Only support bytes range", 400 "Malformed range header.", 416 with no body, 206 | `165 passed in 59.39s`, the focused run of all the items but K6 in its last form | Four headers, one of them valid, for each file; the whole content and its type | None needed |
| K2. An unexpected body has a message | `test_page_script.py` | The real script in Node | 124 passed | 10 failed: an empty error for a code without a message; `TypeError` in `showReceipt`, `showAnswer`, the origin and the catalog; `ask-question is disabled` after a failed catalog | In the run above | A receipt and an answer, `{}`, `null` and a result with no origin, each after a good result; a catalog that is empty, half, HTML, or an error of the API | A first version passed with 72 changed lines; it was replaced by this one, with 38, and RED was seen again |
| K3. The focus outline has enough contrast | `test_page.py` | Unit, over the stylesheet | 124 passed | `['#fff', '#f5f7f9'] == []` | In the run above | Both backgrounds, and the test fails if the stylesheet gets a third one | None needed |
| K4. The heading of the local controls | `test_page.py` | HTTP in process | 124 passed | 2 failed: the new text was not in the page | In the run above | Both local modes. No test read the old text | N/A |
| K5. The origin changes with each result. No production code changed | `test_page_script.py` | The real script in Node | 124 passed | It passed at once: the code was correct. With an origin that is written only once, it fails | In the run above | Recorded, not asked, recorded again | N/A |
| K6. In CI a missing Node is a failure | `test_node_lookup.py` (new) | Unit | N/A (new) | `ImportError: cannot import name 'find_node'` | `4 passed in 1.01s` | `CI` set, empty and not set; Node found | The lookup reads `CI` itself: with the environment as an argument, a failure printed the start of it |
| K7. More spellings in the checker of CI | `test_ci_without_aws.py` | Unit | 124 passed | 14 failed: `not enough values to unpack (expected 1, got 0)` | In the run above | 10 spellings, 4 calls to another workflow, and 2 more accepted lines | None needed |

7 temporary changes of the code, all caught and restored: the origin written once; the error of the catalog not shown; a code accepted without its message; no way to try again; the page always loaded again; the buttons left disabled; a missing Node always skipped.

- **K1**: `create_app` reads the two files once, and the answer is always the whole file, with 200. There is no `ETag` or `Last-Modified` now, so a browser may load both files (10 KB) on each visit. Also checked over a real socket, with the three headers of the finding: 200, the whole file and the content policy.
- **K2**: `call` shows the answer inside its own `try`, so anything that cannot be shown ends in `copy.no_response`, with no result in view. After a failed catalog there is nothing to ask for, so any button loads the page again; if not, the buttons would be enabled and do nothing. A catalog with empty lists is accepted as it comes: no message.
- **K3**: `#b36b00` in place of `#d98200`. Contrast: 4.18:1 on white and 3.90:1 on the background of the page (`#f5f7f9`). Before: 2.94:1 and 2.74:1.
- **K4**: "Recibo sintético o pregunta libre".
- **K6**: `needs_node` is gone: `visit` looks for Node, so no test can use the page without that check. With Node out of the PATH: 64 failed with `CI=true`, 64 skipped without it, and the reason says that what the page shows is not checked.
- **K7**: any `secrets`, any `id-token` that is not `none` in the same line, any `write-all`, and `aws` as a command after any other one. A call to another workflow is listed as `not checkable: ...`. `ci.yml` passes and was not edited. The checker reads lines, not YAML: a local composite action (`uses: ./...`), a script that calls AWS, and text after ` #` inside quotes are not seen.
- `tests/browser.mjs` counts how many times the script asks to load the page again, keeps every listener of a click, and writes nothing for an undefined text, as a browser does.

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/api/test_page.py tests/unit/api/test_page_script.py tests/unit/api/test_manual_live_app.py tests/unit/tools --no-cov -q`: 164 passed |
| Runtime harness | The script in Node against a real server on loopback, and the ranges over HTTP. The correction was not looked at in a real browser: the new colour, the heading and the reload are for 4.10 to 4.13. No paid call and no key |
| Rollback boundary | `assets` and `show_asset` in `app.py`; `call`, `ask`, `setUp` and `start` in `app.js`; one line of `app.css` and one of `local-controls.html`; `find_node`; the two expressions of `test_ci_without_aws.py`; and their tests |

| Command | Result |
|---|---|
| `uv run ruff format --check .` | Exit 0, 185 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 185 source files |
| `uv run pytest -q -rs` | Exit 0, 1794 passed, 17 deselected, none skipped, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat -- data`, also with `--cached` | Empty |

Size of the correction: 31 production lines added and 21 removed: `app.js` 23 and 15, `app.py` 6 and 4, `app.css` 1 and 1, `local-controls.html` 1 and 1. The slice is now 563 changed production lines (it was 553): `app.css` 207, `app.js` 207, `index.html` 87, `app.py` 44, `local-controls.html` 18. Under the stop at 600.

## Known limits after the S4 verification

Recorded, not fixed:

- An amount above 2^53 cents (over 90 trillion pesos) loses precision in the page.
- A field with evidence but no value hides its evidence. No committed recording has that case.
- No listed answer cites two different clauses, so no recorded answer exercises the pairing of each quote with its clause.
- The launcher deletes its temporary folder on Ctrl+C but not on Ctrl+Break.
- No test looks at the page while a request is in flight (the old result hidden, the buttons disabled): those two mutants survive.
- The 400 of uvicorn for a malformed HTTP request never reaches the app, and has no content policy.

## S5a: TDD Cycle Evidence

The container image. Baseline: 1794 passed on `cca0ca7` (reported at launch, not run again). Safety net run before the first change: 453 passed (API, tools, labels, architecture).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 5a.1, 5a.2 | `tests/unit/tools/test_secret_scan.py` | Unit, and the command in its own process | N/A (new) | `ModuleNotFoundError: No module named 'tools.secret_scan'` | `27 passed in 4.01s` | Four kinds of key in three places; a UTF-16 file; seven texts that look like a key; an empty list; the tracked files of this checkout | None needed |
| 5a.3, 5a.4 | `tests/unit/api/test_health.py` | HTTP in process | 453 passed | `ImportError`: `package_commit` and `NotReady` did not exist | `39 passed in 5.30s` | Three modes; seven routes without data, and every route that the app has; 16 ways to damage the data; the last question; a withheld answer, which is a result; five files that are not a commit | The log set-up moved from `__main__.py` to `config.py`, where both entry points use it |
| 5a.5 | `tests/unit/api/test_public_entry.py` | HTTP in process, and the `uvicorn` command in its own process | 453 passed | `ModuleNotFoundError: No module named 'app.api.public'` | In a run of `91 passed, 1 failed`; the failure was a wrong assumption of a test of 5a.3, corrected in the test | Three data directories missing; recordings that cannot be parsed; five variables set | `serving` and `Demo` moved to `tests/web.py`; its own tests pass, `8 passed` |
| 5a.6, 5a.7 | `tests/unit/tools/test_container_smoke.py` | The script against a real server on loopback, and in its own process with `python -I -S` | N/A (new) | `ModuleNotFoundError: No module named 'tools.container_smoke'` | `61 passed in 16.74s` | Another commit, mode or health body; an empty list; four results that are not recorded, for the last sample and the last question; an accepted upload and question; 19 excluded files; four excluded packages; three places for a key | The type of an answer has a name |
| 5a.8 | `tests/unit/tools/test_image_files.py`, and the container | Text of the files, and the container | N/A (new) | The files were written before their text test: that test guards them and did not drive them. The smoke script was written first and is what the image had to pass | Smoke script exit 0 on the first image | Images without samples, with damaged recordings, with an `.env` and a ledger: exit 1 (below) | A check of BuildKit that gives false warnings is off |
| 5a.9 | `tests/unit/tools/test_image_files.py`, `test_ci_without_aws.py` | Text of the workflow | 146 passed in `tests/unit/tools` | `1 failed, 4 passed`: no `docker run` in the workflow | `146 passed`, with `tests/unit/tools` | The commands of the job, read from the YAML, were run on this machine | A `: ` inside a command was not valid YAML; found by parsing the file, corrected |

The start command got one test more in `test_entry_point.py` (a listed item that cannot be answered). It was written after its line in `__main__.py`; without that line it fails. Existing assertions changed: only the list of codes of `test_errors.py`, which has `not_ready` now.

23 temporary changes of the code, all caught and restored: 14 in `app/api`, 7 in `container_smoke.py`, 2 in `secret_scan.py`.

## S5a: CHECK of the image (5a.10), 2026-12-30

Observed on this machine: Docker 29.2.1, Windows, Linux containers, `linux/amd64`. No login to a registry was made for this work.

| Point | Observed |
|---|---|
| Base image | `python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76`. The digest is the one that `docker buildx imagetools inspect` gives, for all architectures; that day `3.12-slim-trixie` had the same one |
| uv | `ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f`, in the build stage only. The version is the one of `ci.yml`, and a test compares them |
| Adapter | `public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0@sha256:17cfd08eff1dfea3f6a9a1e9c65fdac80aa4919b6085e746615530f43f57d2f1`. Version and line from the research (Engram #1242); digest from the registry |
| The adapter reaches the app on loopback | Yes, in the Lambda runtime emulator of `public.ecr.aws/lambda/python:3.12`, in a throwaway image with no network and a read-only file system: the extension registered, asked for `GET /`, and events of the HTTP API (payload 2.0) got health 200 with the commit, the page, a sample, a question, and 403 for an upload, all with the content policy. Not run on real Lambda |
| Start | 1.8 s of initialization in the emulator, with the processor of this machine. The self-check takes about 0.04 s of it. Not a cold start of Lambda: FD.12 measures that |
| Size | `docker image inspect`: 56,239,861 bytes; `docker images`: 228 MB on disk. This Docker uses the containerd store, where the first number is the compressed content. The runner of CI may use the other store and report the uncompressed size, so the two numbers may differ a lot |
| Memory | 79 MB in use after every item was requested, with a limit of 512 MB |

## S5a: The image on this machine

Commands of the job `image`, read from `ci.yml` and run in Git Bash (with `MSYS_NO_PATHCONV=1`, because it rewrites `/tmp` and `/`), in the final state of the files: exit 0.

```
docker build --platform linux/amd64 --build-arg COMMIT="$(git rev-parse HEAD)" --tag nomina-demo .
docker run --detach --name demo --network none --read-only --tmpfs /tmp --env ANTHROPIC_API_KEY=not-a-key --env NOMINA_ALLOW_SPEND=1 --env NOMINA_MODE=local_live nomina-demo
docker exec --interactive --user 0 demo python - --root / --url http://127.0.0.1:8080 --commit "$(git rev-parse HEAD)" < tools/container_smoke.py
docker rm --force demo
```

| Scenario | Result |
|---|---|
| Build | Exit 0, 18 s with the base image already there; `30 receipts written` in the build stage |
| Smoke script | `nothing is wrong`, exit 0: 6 samples, 20 questions, page, script, stylesheet, both inputs refused, every file of the image |
| Same container, another commit | Exit 1, `health: 200 {...}` |
| No samples (an empty directory over them) | Exit 1, `health: 503 not_ready`; the page still loads; the log says `the demo is not ready: SamplesMissing` |
| `extraction.jsonl` that cannot be parsed | Exit 1, 503; the log says `ValidationError` |
| An `.env` and a ledger mounted in the image | Exit 1, both named |
| Inside | User `nobody`, only the interface `lo`, `/app` cannot be written, `/tmp` can. 18 packages, none of the excluded ones |

Every container started here was removed, and `docker ps -a` shows none of them. The images left: `nomina-demo:latest`. The one with the emulator and the tag `s5a` were deleted.

## S5a: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/tools tests/unit/api/test_health.py tests/unit/api/test_public_entry.py --no-cov -q`: 192 passed |
| Runtime harness | The container, above. The job `image` has not run in GitHub |
| Rollback boundary | Delete `Dockerfile`, `.dockerignore`, `app/api/public.py`, the two tools and their tests, the job `image`, the step of the key scan and `/COMMIT` in `.gitignore`; revert health, `not_ready`, `self_check` and `package_commit`. The local demo does not depend on them, except for `self_check`, which it calls when it starts |

## S5a: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 38 packages checked; `uv.lock` did not change |
| `uv run ruff format --check .` | Exit 0, 193 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 193 source files |
| `uv run pytest -q -rs` | Exit 0, 1936 passed, 17 deselected, none skipped, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git ls-files -z \| uv run python tools/secret_scan.py` | Exit 0, 248 files, no key |
| The commands of the job `image` | Exit 0 |
| `git diff --cached --stat -- data app/core` | Empty |

## S5a: Size

451 changed production lines (434 added, 17 removed), over the forecast of 200-240 and over the budget of 400: `container_smoke.py` 182, `secret_scan.py` 40, `public.py` 34, `Dockerfile` 33, `ci.yml` 31, `app.py` 30, `service.py` 29, `config.py` 24, `__main__.py` 18, `.dockerignore` 14, `schemas.py` 8, `.gitignore` 3, `settings.py` 3, `errors.py` 1, `labels.py` 1. The smoke script is what passes the forecast. It was counted when everything was done, not on the way.

`delivery_strategy` is `ask-on-risk`, so the slice stops here. The split point of the tasks is "the two tools first", but the tests of the smoke script run it against the public entry and its health check, so that script cannot go first. Proposed instead, with no line changed:

| PR | Tasks | Files | Lines |
|---|---|---|---:|
| S5a-1, health and public entry | 5a.1 to 5a.5 | `secret_scan.py`, its step in `ci.yml` (2 lines), everything in `app/`, `test_secret_scan.py`, `test_health.py`, `test_public_entry.py`, `test_entry_point.py`, `test_errors.py`, `tests/web.py` | 190 |
| S5a-2, image | 5a.6 to 5a.11 | `container_smoke.py`, `Dockerfile`, `.dockerignore`, `.gitignore`, the job `image`, `test_container_smoke.py`, `test_image_files.py` | 261 |

S5a-1 was checked alone, in a copy without the files of S5a-2: its focused tests, 191 passed and 1 failed (the scan of the tracked files, because the copy was not a Git repository), and `mypy` clean. The alternative is a `size:exception` for one pull request.

## S5a: Decisions and open points

- `create_app` takes the commit as an optional argument, `unknown` by default. The design has it as required; this way the tests and the local demo of S1 to S4 did not change.
- `COMMIT` is shown only when it is 40 hexadecimal characters. An image built without the argument says `unknown`, and the smoke script fails.
- `not_ready` is a new code of the catalogue, from the table "Errors" of the design. Without valid data, any address under `/api/` and any method answer it, the refused inputs included.
- `python -m app.api` runs the self-check too, so its health check is true. With damaged data it does not start; before, it started and failed on that item.
- The self-check does not judge an answer that the rules withhold: it is a result.
- The key formats are in both tools, because the smoke script goes alone into the container. A test compares them.
- The smoke script compares the directory of the app with a list of what may be there, so a new kind of file in `app/` or `data/` fails until it is added there and in `.dockerignore`.
- `--first-only` of the smoke script is for S5b: the API of the design accepts 2 requests per second.
- It needs `--user 0` to read every file: the image runs as `nobody`.
- `uvicorn` starts with `--workers 1`, or `WEB_CONCURRENCY` would choose. It also reads variables of its own (`UVICORN_*`), for options that the command does not give. None changes the mode.
- The key scan finds the formats of AWS and Anthropic only. An AWS secret key is found by the name beside it. It does not read compressed content or the history of Git.
- PyYAML was used twice to parse `ci.yml`, outside the project environment. The first time `uv` was allowed to use the network, so it may have asked the public package index; the second was offline. `uv.lock` did not change.
- For REL.3: the commands of the image are not in `AGENTS.md` yet.

Unproven until CI runs: the job `image` and the key scan on the runner, the pulls from Docker Hub, GitHub and the public registry of AWS from there, and the size that its Docker reports.

## S5a: Correction after the independent verification, 2026-12-30

Verdict of the verification: pass with notes. No defect in the image, the public mode, the health check or the app without data; the weak spots were in the two checkers. It tried 55 mutants: 39 killed, 16 survived the unit tests. This is the one bounded correction of S5a, with five items, and all of them were done. The user accepted the size exception of the slice, as one pull request, on 2026-12-31 (date as given at launch). Safety net: 146 passed in `tests/unit/tools`.

| Item | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| V1. The files of the image | `test_container_smoke.py` | Unit, over fake trees | 146 passed | `ImportError: cannot import name 'PACKAGES'` | `229 passed`, `tests/unit/tools` | 17 more excluded files; 9 packages in 3 directories; metadata outside those directories; a `.bin` of the limit and of one byte more; the lock | One expression for every file of the image, in place of one for the directory of the app |
| V2. The forms of a key | `test_secret_scan.py`, `test_container_smoke.py` | Unit, and the command in its own process | 146 passed | 28 failed. The two false positives below: 2 failed | In the run above; with the false positives, `67 passed` | 13 spellings of a secret key; the zero byte at each side; texts that are too short, too far, or only words | One search over both texts |
| V3. What the `Dockerfile` must say | `test_image_files.py` | Text of the files | 5 passed | No production code changed: the file was correct, so the five tests passed at once. Each one fails with its mutant (8 below) | `264 passed`, `tests/unit/tools` | User removed and changed; both places of the port, and a variable that changes it | N/A |
| V4. Steps that cannot fail | `test_image_files.py` | Text of the workflow | 5 passed | 1 failed: the size step, with its pipe. A pipe at the end of a line: 1 failed | In the run above | 10 steps that cannot fail, and two that can | None needed |
| V5. The answers | `test_container_smoke.py` | The script against a real server on loopback | 106 passed | 18 failed | In the run above | Redirects to a right answer; one more and one less; three catalogs; a field missing and an error code; the policy in four addresses | The content policy is checked in one place |

44 temporary changes, all caught and restored: 8 in the `Dockerfile`, 3 in `ci.yml`, 12 in `secret_scan.py`, 21 in `container_smoke.py`. The test for a key in the first of several files passed at once, because the code was correct: the mutant proves it.

Of the 16 mutants that survived, the 8 that were named at launch are now killed: only the last file is scanned; a missing file is skipped; no `USER nobody`; the adapter outside `/opt/extensions`; the default groups; no `COMMIT`; port 8000; `|| true` in the smoke step. The other 8 were not listed at launch, so nothing is said about them here.

- **V1**: the script has the expected files of the whole image. Outside `/etc`, `/root`, `/run`, `/usr` and `/var`, only the app, `/opt/venv` and the adapter may exist. In every place, a list of names is excluded: `eval`, `tests`, `openspec`, `CLAUDE*.md`, `AGENTS.md`, notes, `.env`, the ledger, `*.onnx`, `*.safetensors`; also a `*.bin` over 1 MB (the image has no `.bin`, and a model has many MB). In `site-packages` and `dist-packages`, everything must be in the `RECORD` of an expected distribution. `PACKAGES` is that list, the 18 distributions and `pip`; a test compares it with `uv.lock`, and its comment says how to refresh it.
- **V2**: the script goes alone into the container, so the copy stays; the test compares the formats and `keys_in`. The prefixes `ABSK` and `bedrock-api-key-` were written from memory and are **unverified** against the documentation of AWS. A secret key is 40 characters that start within 40 characters of its name.
- **False positives of V2**: none in the tracked files. Two in programs of the base image, `libc.so.6` and `sqv`, where names follow each other with no space. Solved in the pattern, with no list of exclusions: the name must end there, and 40 letters in a row are words. A random key of 40 letters only, about 1 in 4,000, is not found.
- **V4**: the size goes only to the summary of the job now, not to its log.
- **V5**: 6 samples, 20 questions and the fields of a result are constants beside the other expected data of the script, not arguments. The tests with the real data fail if they change. An error is an answer like any other, and no redirect is followed.
- **Not in the request**: `test_every_listed_item_is_asked_for` failed once here with code that this correction had not changed yet. The server refuses an input before it reads it, and closes; on Windows the client can lose that answer (`ConnectionAbortedError`, 2 of 150 runs of the script). The script asks a second time when nothing answers. It was not seen in the container.
- The smoke script takes about 20 s in the container on this machine: it searches every file for six formats, twice.

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/tools --no-cov -q`: 264 passed |
| Runtime harness | The image rebuilt and run as the job `image` does: `nothing is wrong`, exit 0. An image with `eval` in `/srv`, a note, and `anthropic` in `/srv` and in `site-packages`: exit 1, everything named. Both containers and that image were removed |
| Rollback boundary | `tools/container_smoke.py`, `tools/secret_scan.py`, one line of `ci.yml`, and the tests of `tests/unit/tools`. Nothing in `app/`, `Dockerfile` or `.dockerignore` changed |

| Command | Result |
|---|---|
| `uv run ruff format --check .` | Exit 0, 193 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 193 source files |
| `uv run pytest -q -rs` | Exit 0, 2054 passed, 17 deselected, none skipped, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git ls-files -z \| uv run python tools/secret_scan.py` | Exit 0, 248 files, no key |
| `git diff --cached --stat -- data app/core uv.lock` | Empty |

Size of the correction: 131 production lines added and 64 removed, 67 more in total: `container_smoke.py` 112 and 56, `secret_scan.py` 18 and 7, `ci.yml` 1 and 1. The slice goes from 451 to 518 changed production lines, under the stop at about 520: `container_smoke.py` 238, `secret_scan.py` 51, and the rest as in "S5a: Size".

## Known limits after the S5a verification

Recorded, not fixed:

- `self_check` does not notice a list cut short or one sample replaced by another: health still answers 200. The smoke script does count the two lists.
- `UVICORN_FACTORY=1` stops the server, and `UVICORN_LIMIT_CONCURRENCY=1` gives plain 503 answers without the content policy. Only an operator can set either.
- The code of the live adapters is in the image, without its SDK.
- `pip` and `perl` come with the base image.
- The key scan does not cover base64, keys split across lines, keys in the names of files, or the history of Git.
- A folder of a package without metadata, inside `/usr`, `/etc`, `/root`, `/run` or `/var` but outside `site-packages`, is not found. Nor is an extra folder in a namespace of an expected package, such as `opentelemetry`.
- The check of the steps reads the text of `ci.yml`, not YAML, and only the job `image`.
- Real Lambda (cold start, file system, user, event translation) and the runner of GitHub remain unproven until S5b and the first run of CI.
- The numbers of the verification: 55 mutants, 39 killed, 16 survived the unit tests.

## S5b: TDD Cycle Evidence

The templates and the deploy workflow. Safety net before the first change: `tests/unit/infra` and `tests/unit/tools`, 270 passed. Nothing was asked of AWS, and nothing was deployed.

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 5b.1 | None | N/A | 270 passed | Not applicable: two development dependencies, with no behavior | `uv lock --check` and `uv sync --locked`, exit 0. `uv.lock` adds `types-pyyaml` only: `pyyaml` was already there | N/A | N/A |
| 5b.2, 5b.3 | `tests/unit/infra/test_deploy_templates.py` | Unit, over the parsed templates | N/A (new) | `5 failed, 19 passed, 25 errors`: `FileNotFoundError` on `infra/bootstrap.yaml` and `infra/app.yaml`. The 19 that passed test the loader, the two checkers and `budget.yaml` | See 5b.4, 5b.5 | 11 forbidden texts; 6 actions that no role may have; 7 subjects; 4 image addresses | None needed |
| 5b.4, 5b.5 | The same | Unit | N/A (new) | As above | `55 passed in 0.42s`, `tests/unit/infra` | 32 temporary changes of the templates | None needed |
| 5b.6 | `tests/unit/tools/test_deploy_workflow.py` | Unit, over the parsed workflow; and its commands in a real Bash, with fake `aws`, `docker`, `curl` and `python3` | N/A (new) | `1 failed, 22 errors`: `FileNotFoundError` on `.github/workflows/deploy.yml` | See 5b.7 | 8 places where a run can fail: each one stops it, and nothing after it runs | None needed |
| 5b.7 | The same | The same | N/A (new) | As above | `23 passed in 10.29s` | 23 temporary changes of the workflow | The variable of the registry was named `REPOSITORY`; tests pass after the change |

72 tests added. 55 temporary changes, made on a copy outside the repository: 54 caught. The other one, `set +e` before the last command of the last step, changes nothing, because that command gives the result of the step. One of the 54 was caught because it was not valid YAML any more, so it was repeated in a valid form, and was caught too.

## S5b: CHECK (5b.8), unverified until the first run

| Point | What is known | What is not |
|---|---|---|
| The action that assumes the role | `aws-actions/configure-aws-credentials` v6.3.3, pinned to `789683517d297d8e6dae7a179e3ab5483a61a739`, which is what the tag points to. Its source was read: with OIDC it sends no session tags, so the trust needs only `sts:AssumeRoleWithWebIdentity`, and it gives the account number as an output although it hides it | It has not run in this repository |
| The AWS CLI on the runner | The list of software of `ubuntu-24.04` (image 20261129.29.1) has AWS CLI 2.42.5, Buildx 0.39.1, Docker 28.0.4, Python 3.12.3 | The workflow does not install or check it, and no command of it has run |
| The ECR read actions for `UpdateFunctionCode` | The deploy role has `ecr:BatchGetImage` and `ecr:GetDownloadUrlForLayer`. The Lambda guide asks for those two, and for `ecr:GetRepositoryPolicy` and `ecr:SetRepositoryPolicy`, of whoever creates a function | Whether an update needs the last two. The role does not have them: the spec does not allow a change of the policy, and the template has the permission that Lambda would add |
| The repository policy | It allows only the one function, with `aws:SourceArn` | The guide shows that condition only between accounts, and as `function:*`. If the stack of the function fails on access to the image, look here first. Lambda may also add a statement of its own when a person with permission creates the function: check the policy after FD.6 |
| The subject | The template accepts both formats, for the environment `demo` only. The first step prints the real one | The format of this repository (FD.2) |
| The trigger | As the design says | That a push runs the file of the pushed branch |
| The push of the image | With the flags of the workflow, this machine pushed one `linux/amd64` manifest (Docker v2, no index, no attestations) to a local registry | The same with the image store of the runner, and in ECR |

## S5b: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/infra tests/unit/tools/test_deploy_workflow.py --no-cov`: 78 passed. The same in a `python:3.12-slim` container, for Linux: 78 passed, none skipped |
| Runtime harness | The commands of every step ran in Bash against the fakes. Apart from them, the image was built with the flags of the workflow, pushed to a registry on loopback and started: `container_smoke.py --first-only` exit 0, and with another commit exit 1. `cfn-lint` 1.64.0 (`us-east-1`): no error or warning in the three templates, and two informative notes that the log group has no deletion policy, which is intended. `actionlint` 1.7.12: exit 0. Real AWS and GitHub: not run |
| Rollback boundary | Delete `infra/bootstrap.yaml`, `infra/app.yaml`, `.github/workflows/deploy.yml` and their two test files; remove the two lines of `pyproject.toml` and lock again. Nothing else depends on them |

The two linters ran outside the project environment and are not dependencies. The containers, the local registry and the image of this check were removed; the image `rhysd/actionlint:latest` stays on the machine.

## S5b: GATE, 2027-01-01

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 40 packages checked |
| `uv run ruff format --check .` | Exit 0, 195 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 195 source files |
| `uv run pytest` | **Exit 1**: 1 failed, 2162 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `uv run pytest tests/unit/infra tests/unit/tools/test_deploy_workflow.py --no-cov` | Exit 0, 78 passed |
| `tools/secret_scan.py` over the new and changed files | Exit 0, 7 files, no key |

The failure is `tests/unit/api/test_page.py::test_a_narrow_table_shows_the_state_under_its_field`. It is in the base, not in this slice: this checkout has `app.css` with CRLF (`core.autocrlf=true`), and the expression of the test wants LF. In two clean exports of `8967a75`, it fails with CRLF and passes with LF. The whole suite passes, 2163, in the LF export with the changes of this slice. Nothing was changed for it here, because `app/` and that test are not of S5b. Task 5b.9 stayed open until the correction below: the user chose to correct the test.

## S5b: Size

298 changed production lines: `bootstrap.yaml` 116, `app.yaml` 100, `deploy.yml` 80, `pyproject.toml` 2. Forecast 250 to 290, budget 400. With `infra/budget.yaml` (4), which the user had changed before, 302; with `gates.md` too (10), 312. Counted with `wc -l` for the new files and `git diff --numstat` for the others; tests and `uv.lock` excluded.

## S5b: Decisions and open points

- **The account number is hidden** in the logs and in the summary (`mask-aws-account-id`), because the repository and its logs are public. So the `ImageUri` of run 1 shows `***` in its place. For FD.6, put the number back, or copy the address from the console of ECR. `app.yaml` refuses an address with `***`, or without a digest.
- The workflow does not look for the function first. It always writes the image in the summary, and then the update fails if there is no function.
- `app.yaml` and the workflow use one name, `nomina-demo`, for the function and the repository. A test compares them.
- The tag of an image can be written again, because FD.7 repeats the run for the same commit. What is deployed is the digest.
- Three runs in a row that publish and do not deploy would let the lifecycle rule delete the image in use. Look at it before a third one.
- `CreateOidcProvider` must be `false` if the account already has the provider of GitHub.
- The time in the summary is the first request after an update. FD.12 still has to measure the function when idle.
- The check sends about 10 requests, and the burst is 10. A 429 there means that someone else was using the demo.
- `infra/budget.yaml` has no change of this slice. The docstring of its test says that the project has no YAML library, which is not true any more.

Spec and design:

- The spec says that no role may create resources. The function role of the design has `logs:CreateLogStream`, which it needs to "write its own logs". It is taken as part of that permission. Solved by amendment 13, in the correction below.
- The design has a permission for the API to call the function (`AWS::Lambda::Permission`), which is not in the table of the spec. It is not a role nor the policy of the repository. It is limited to that API, its stage and its route, as the guide of API Gateway writes it.
- The design has the image address in the summary and says nothing about the account number in it. See the first point.
- The spec trusts one repository. The template can only check the form of the subject, so the right repository depends on what the user types.

## S5b: Correction after the independent verification, 2027-01-02

The one bounded correction of S5b, with the four items that the user accepted. Safety net: `1 failed, 150 passed` in `tests/unit/infra`, `test_deploy_workflow.py` and `test_page.py`; the failure is item C3. The templates did not change. Nothing was asked of AWS.

| Item | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| C1 (F3). Tests that passed on a wrong file | `test_deploy_workflow.py`, `test_deploy_templates.py` | Unit, over the parsed files | 78 passed | The files were correct, so the proof is by mutation: with the old tests, the seven mutations survived (78 passed each) | `81 passed` without a mutation; each of the seven makes one test fail (table below) | 3 more mutations of the workflow: a variable, a time limit of the job, a setting of a step | The deny lists are now exact sets |
| C2 (F4). The time of the first request | `test_deploy_workflow.py`, its commands in a real Bash with a fake `curl` | The same | 78 passed | `3 failed, 78 passed`: the summary had `3.25`, with no status, and an error did not stop the step | `81 passed` | 200, 429 and 503; without `--fail`, without the status, and with `\|\| true`: all caught | None needed |
| C3. Line endings in the page test | `tests/unit/api/test_page.py` | Unit | 1 failed, 72 passed | `ValueError: not enough values to unpack`: the test of this checkout, with CRLF | 73 passed with CRLF; 73 passed in a copy with LF | Both endings | None needed |
| C4. Amendment 13 | `test_deploy_templates.py` | Unit | 55 passed | `test_the_function_only_writes_its_own_log` already had the exact statement, so no test was added. Proof by mutation: `*`, another log group, and also `logs:CreateLogGroup` make it fail; the same action in the deploy role fails in the test of that role | `81 passed` | 4 mutations | The docstring of `too_wide` says what the amendment says |

| Mutation of F3 | Test that fails now |
|---|---|
| `continue-on-error: true` in the job | `test_its_job_runs_in_the_protected_environment_and_has_no_other_setting` |
| `if: false` in the job | The same |
| `runs-on: self-hosted` | The same |
| `defaults` with `shell: sh` in the job | The same |
| `DisableExecuteApiEndpoint: true` | `test_every_request_goes_through_the_api_to_the_function` |
| `ImageTagMutability: IMMUTABLE` | `test_the_repository_has_a_name_two_policies_and_no_other_setting` |
| An invented property of the stage | `test_the_only_stage_has_a_rate_and_a_burst_limit` |

All 17 mutations were made on a copy outside the repository, and all are caught.

- **C2**: the design does not say that this measurement may fail without failing the deploy, and the workflow must succeed only when the public address answers. So an error in the first request now fails the run, where before the smoke script could still pass a moment later. The line is in the summary in both cases: `First request after the update: HTTP 503, 0.0015 s`. If that first answer is a passing 429 or 503, run the job again.
- **C2, the fake**: its first version failed on a format that starts with `-`, which is how `printf` works and `curl` does not. The fake was corrected, not the workflow.
- **C3**: no other test of that file needs the line endings, and none failed. `.gitattributes`, the Git configuration and `app/` did not change.
- **C4**: amendment 13 is in the spec and in "Spec issues" of `design.md`.

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/infra tests/unit/tools/test_deploy_workflow.py tests/unit/api/test_page.py --no-cov`: 154 passed |
| Runtime harness | The `curl` command of the step, with the real `curl` 8.18.0 against a server on loopback: 200, exit 0; 503, exit 22 with `HTTP 503` in the summary; no server, exit 7 with `HTTP 000`. `actionlint`, from the image already on this machine and with no network: exit 0. Real AWS and GitHub: not run |
| Rollback boundary | The `curl` lines of `deploy.yml` with their tests; the other tests; one line of `test_page.py`; amendment 13 in the spec and the design. Each one can be reverted alone |

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 40 packages checked |
| `uv run ruff format --check .` | Exit 0, 195 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 195 source files |
| `uv run pytest` | Exit 0, 2166 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `tools/secret_scan.py` over the slice, its tests and this folder | Exit 0, 39 files, no key |

Size: 299 changed production lines, one more than before: `bootstrap.yaml` 116, `app.yaml` 100, `deploy.yml` 81, `pyproject.toml` 2. Budget 400.

Seen and not changed: the tests read the `Properties` of each resource, so an attribute beside them (a `Condition` or a `DeletionPolicy`) is not seen, except in the provider of GitHub.

## First deploy: tasks of the user (2027-01-02, UTC-6)

Evidence of the manual tasks FD.1 to FD.4. The outputs of AWS CloudShell are as the user reported them; the GitHub settings were read through the API.

| Task | What was seen |
|---|---|
| 5b.10 | Pull request #46 squash-merged into `develop` as `5a69b3a`, with the three checks green |
| FD.1 | Environment `demo`: one required reviewer (the owner, self-review allowed), deployment branches `main` and `release/*`. Administrators may bypass the rules (the default of GitHub) |
| FD.2 | The repository uses the immutable subject, with the ids of the owner and the repository. The suffix `:environment:demo` was added by the form that `infra/bootstrap.yaml` documents; run 1 prints the real subject |
| FD.3 | `nomina-demo-budget` was `UPDATE_COMPLETE`. The account had no GitHub OIDC provider, so `CreateOidcProvider` stayed `true`. `nomina-demo-bootstrap` was created in us-east-1 from `infra/bootstrap.yaml` at `5a69b3a` and reached `CREATE_COMPLETE` |
| FD.4 | The environment holds the secret `AWS_DEPLOY_ROLE_ARN` and the variable `AWS_REGION` (`us-east-1`); the repository holds no secret and no variable. Lambda concurrency of the account: 10, all unreserved, shared with the other functions of the account |
