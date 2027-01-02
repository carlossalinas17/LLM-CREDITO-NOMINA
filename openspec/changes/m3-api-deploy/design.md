# Design: Demo API, Page and Deploy (Milestone 3)

One FastAPI app over the two existing use cases, one static page in Spanish, and a container image on Lambda behind an HTTP API. The composition root moves from `eval/` to `app/`. Nothing in `app/core` changes.

**Review first**: D1, D6, D8, D13, D14, D20, D23, D24; then "First deploy and Gitflow", "Zip fallback: real cost", "Spec issues" and "Open Questions".
**Precedence**: the specs `demo-app` and `demo-deploy` win wherever this design differs from them.
**Verified, not run**: every symbol cited was read in this worktree (`feat/m3-api-deploy-planning`) on 2026-12-30. Nothing was run, installed or deployed.
**External facts**: only from the research (Engram #1242), with its marks: **V** verified, **P** partly verified, **N** not found. **U** marks behaviour of a library or platform that the research does not cover; it comes from the designer's knowledge and is confirmed by the first test or run that uses it. No U fact is load-bearing without a named check.
**Confirmed by the user (2026-12-30)**: no Textract, scans, S3 or DynamoDB; public demo in replay only, with samples and listed questions only and no key; live calls, upload and free text only on the author's machine; at most 30 live calls on the same ledger, each paid run approved at the time; container image first, then zip, then GitHub Pages; HTTP API, not a function URL; the three gate dates. Everything else below is the designer's choice.
**Size**: over the 800-word budget of the design skill, because the launch asked for IAM, tests and file lists per slice.

## Technical Approach

Hexagonal, as in Milestones 1 and 2. Dependency direction: `app/api` -> `app/composition` -> `app/infrastructure` -> `app/core`. `eval` imports `app`; `app` never imports `eval` (new architecture test). The API layer has no business rule: it selects a use case, maps the typed result to a schema with Spanish labels, and maps errors to a fixed envelope.

Replay stays real: in every mode the PDF is read, the rules run and the citations are checked on each request. Only the reply of the model is recorded.

## Architecture Decisions

| # | Decision | Choice | Rejected | Rationale |
|---|---|---|---|---|
| D1 | Composition root | `app/composition.py`, made by renaming `eval/wiring.py` (`git mv`) and writing a thin new `eval/wiring.py` | A new file plus deletions; builders inside `app/api` | A rename shows only the changed lines (about 45) instead of about 340 moved ones. Composition stays free of FastAPI, so `eval` keeps using it |
| D2 | What stays in `eval/wiring.py` | `trial_answer_store`, `live_extractor`, `live_answer_writer` (the `Recording*` wrappers), `bedrock_client`, and explicit re-exports (`import ... as ...`) of the moved names | Editing the 21 files that import `eval.wiring` | Recording and trials are evaluation concerns. mypy is strict, so re-exports must be explicit. Tests that patch a moved builder (`anthropic_client`, `embedding_model`, `EMBEDDING_INPUT_TOKENS`) change their patch target to `app.composition`; no assertion changes |
| D3 | Spanish labels | `app/labels.py`: `FIELD_LABELS` moved from `eval/table.py`, plus labels for every review reason, withheld reason, origin, mode, error code and sample | Labels in the page; labels in `app/api` | One place, tested for completeness against the enums; `eval/table.py` imports it, so the README table is unchanged |
| D4 | Web stack | `fastapi`, `uvicorn`, `python-multipart` in `dependencies`; `httpx` in `dev` (test client); `pyyaml`, `types-pyyaml` in `dev` from S5b. Versions are resolved by `uv lock` in the slice | A group `api` | The image installs the base dependencies only; a group would add a flag to every command |
| D5 | Layers of `app/api` | `service.py` (no FastAPI import: use cases, catalog, limits), `presenters.py` (domain to schema), `schemas.py`, `errors.py`, `app.py` (`create_app`) | Logic in route functions | The service and the presenters are tested without HTTP |
| D6 | Mode selection | By entry point, not by a variable. `app.api.public:app` is always public and reads no variable. `python -m app.api [--local [--live]]` is the only way to a local mode | `NOMINA_MODE` in the environment; one module-level app that reads the environment | The image cannot be widened by configuration (spec: "always public", "cannot be widened by a key"). No configuration means public |
| D7 | Local modes on this machine only | `demo_config()` refuses a local mode whose host is not `127.0.0.1`, `localhost` or `::1`, before the server starts. Only `__main__` builds a local app, and it passes the host to `uvicorn.run` | Trusting the operator | Spec scenario "Local mode on another address" |
| D8 | Cross-site requests to a local app | In local modes, a dependency on the upload and free-text routes requires the `Host` header to name a loopback host and the header `X-Requested-With: nomina-demo`. No CORS middleware exists | A per-start token; an `Origin` check alone; nothing | A form of another site cannot set a custom header, and a script would need a preflight that nothing answers. The `Host` check covers DNS rebinding, which a token would not. Smallest protection for a single-user tool |
| D9 | Errors | Body is always `{"code", "message"}` with a fixed Spanish message. Handlers replace the framework's validation error and its HTTP errors. An outermost middleware catches everything else, logs the exception type and returns 500, so nothing reaches the server's error logger. The server access log is off; the middleware logs method, route template, status and milliseconds | The default 422 body (echoes input); a handler for `Exception` alone | Starlette re-raises after a 500 handler so the server logs the traceback, message included (U; proven by the test of "Unexpected error", which reads `caplog` and stderr). The access log would print a question sent in the URL |
| D10 | Upload | Multipart with `UploadFile`, behind an ASGI middleware that counts received bytes and answers 413 past the cap of the route. Each file is then measured with `len()` of the bytes read. Pages are counted by PDFium before the use case | `Content-Length`; base64 inside JSON; a streaming parser | Measures what was received. The cap bounds what the framework spools before the route runs (U) |
| D11 | PDFium lock | One module-level `threading.Lock` in `pdf_text_reader.py` around every `pypdfium2` call (`_text_of`, new `page_count`) | A lock around the use case; `async` routes | The adapter owns its thread safety, the evaluation is covered too, and a live call is not serialized |
| D12 | Live path | A second pair of use cases built with the bare `AnthropicExtractor` and `AnthropicAnswerWriter`. Samples and listed questions always use the replay pair, in every mode | Reusing `live_extractor` / `live_answer_writer` | Those wrap `Recording*`, which write the published recordings (trap 3 of the exploration) |
| D13 | Cap of 30 calls | `SpendGuard(max_calls=...)` and `CallCapReached(SpendStopped)`. `MAX_LEDGER_CALLS = 61 + 30` in `app/settings.py`. Every guard is built by `composition.spend_guard`, so `eval record` is capped too | A counter in the API; a second ledger | The spec counts calls "from the app or from a command". One check, inside the lock of D14, before the reservation is written |
| D14 | Ledger safety | `SpendGuard` takes a `threading.Lock` and re-reads the ledger from disk at the start of `reserve`, `settle` and `spent`. `settle(index)` replaces the entry only when it still equals the reservation it wrote; otherwise the worst case stays | A lock file; another file format; a ledger per process | The ledger only appends and keeps its order (`test_readme_statements.py` relies on it), so an index stays valid. Covers both spec scenarios. Not covered: two processes writing within the same few milliseconds; accepted, because one person starts each approved paid run. A lock file that survives a crash would block every paid run |
| D15 | Failed use case to error code | By `AnalysisFailed.error_type` / `AnswerFailed.error_type` (table "Errors"). In a live route an unknown type is `live_call_failed`; elsewhere it is `internal_error` | New exception plumbing in `paid_call` | No change to Milestone 1 and 2 code on the paid path. Cost: a defect of our own code in a live route is reported as a failed call (see Spec issues) |
| D16 | Retriever per mode | Replay routes use `policy_retriever` (committed vectors only): a new question raises `VectorMissing`, mapped to `no_recording`, with or without the model installed. Live free text uses `answering_retriever` | The local model in replay | Spec scenario "New question in replay" |
| D17 | What is listed | Six samples named in `app/settings.py` (`DEMO_SAMPLES`); all 20 frozen questions, read from `questions.json` by id and text | The 30 receipts; a hand-picked question list | Candidates: `nomina-004` (clean, loan 009), `nomina-001` (clean, no loan), `nomina-022` (extraordinary), `nomina-025` (net pay altered), `nomina-026` (RFC check digit), `nomina-030` (differs from its XML; the only one analyzed with its XML, as in `eval/runner.py`). Confirmed by the S2b test of "Clean receipt" |
| D18 | Page | `app/api/static/`: `index.html`, `app.js`, `app.css`. Data from `GET /api/catalog` and the `POST` routes. In a local mode the server inserts `local-controls.html` at a marker; in public mode the marker is removed | A framework or a build step; hiding controls with CSS | The scenario "Public page" is checked on the served HTML |
| D19 | Health | The service runs every listed item once when it is built. Failure gives an app whose `/api/*` routes answer 503. The commit is read from the file `COMMIT`, written when the image is built | Failing to start; a commit in a variable | The page still loads and says why; a function setting cannot change the reported commit |
| D20 | ASGI on Lambda | Lambda Web Adapter 1.1.0 as an extension; the container runs `uvicorn` on port 8080 | Mangum; Lambda Web Functions | The same process runs locally, in CI and on Lambda, so CI tests the real container with plain HTTP. Adapter: V. Mangum on payload v2: P. Web Functions: zip only, V |
| D21 | Image | Two stages on one Python 3.12 slim base, `linux/amd64` only. An allowlist `.dockerignore` | The AWS Python base image (V; it stays the fallback base, with its entry point replaced) | The adapter needs no Lambda runtime in the image. The exact base reference is pinned by digest in S5a (U) |
| D22 | Image test in CI | Job `image` in `ci.yml`: build, report size, run with `--network none --read-only --tmpfs /tmp`, then pipe `tools/container_smoke.py` into `docker exec` | Publishing a port | `--network none` leaves only loopback, so requests are made inside the container. The script is not in the image |
| D23 | Infrastructure | CloudFormation, three templates applied by the user in the console: `budget.yaml`, `bootstrap.yaml`, `app.yaml` | One template with a condition, applied twice (the research has it only as an inference); SAM, CDK, Terraform | The image must exist before the function (V), so two steps are needed anyway. No tool to install |
| D24 | Deploy workflow | `deploy.yml`, triggers `workflow_dispatch` and `push` to `release/**`; one job in environment `demo`; deploys by digest; green only after the public URL is verified | A trigger on `develop` or `main` pushes | See "First deploy and Gitflow" |
| D25 | Numbers | Throttle: 2 requests per second, burst 10. Function: 512 MB, 15 s. Logs: 14 days. Budget: USD 3 a month (Spec issue 11) | Reserved concurrency (cannot be set on a quota of 100 or less, V) | A page load is 4 requests. Throttling is best effort (V). The exploration estimated about USD 20 a month for a nonstop flood at 2 per second (arithmetic, not measured) |
| D26 | S2 and S4 | Split in the design: S2a mapping, S2b HTTP, S2c upload and local; S4a markup and behaviour, S4b stylesheet | One PR each | Their forecasts are 400 or more before any overrun |

## Composition root (S1)

| Moves to `app/composition.py` | Stays in `eval/wiring.py` |
|---|---|
| `Approval`, `approve`, `RunNotApproved`, `NoAnswerWriter`, `answer_model_id` | `trial_answer_store` |
| `recording_store`, `answer_store`, `ledger_path`, `vector_store`, `spend_guard` | `live_extractor`, `live_answer_writer`: they wrap the new bare builders in `Recording*` |
| `replay_extractor`, `replay_answer_writer` | `bedrock_client` |
| `PolicyRetrievers`, `policy_retrievers`, `policy_retriever`, `answering_retriever`, `local_embedder`, `embedding_model`, `anthropic_client` | Explicit re-exports of everything on the left |

New in `app/composition.py`: `load_policy` (from `eval/policy_questions.py`, which re-exports it), `receipt_analysis(extractor) -> AnalyzeReceipt` (the construction now in `eval/runner.py`), `anthropic_extractor(guard)`, `anthropic_answer_writer(guard, provider)`. `DATA_DIR` moves to `app/settings.py`; `eval/corpus/build.py` re-exports it. The SDK and model imports stay inside their loader functions.

Proof of no change: `eval run --check` passes with the README block and the recordings byte-identical; no test assertion changes.

## API (S2, S3)

### Modes

| Mode | Started by | Upload, free text | Key |
|---|---|---|---|
| `public` | `uvicorn app.api.public:app` (the image), or `python -m app.api` | 403 `public_demo` | Never read |
| `local_replay` | `python -m app.api --local` | Replay; `no_recording` without one | Never read |
| `local_live` | `python -m app.api --local --live` with `NOMINA_ALLOW_SPEND=1`, groups `live` and `embed` | Real call | From the environment, by the SDK |

`demo_config(local, live, host, environment)` raises `ConfigRefused`, naming the cause, for `--live` without `--local`, for a non-loopback host in a local mode, and for a missing confirmation (`approve(Provider.ANTHROPIC, live, "", environment)`). `__main__` calls it, then builds the Anthropic client, before `uvicorn.run`. The mode is visible in `GET /api/health`, in `GET /api/catalog` and in a banner of the page.

### Routes

| Route | Slice | Result |
|---|---|---|
| `GET /`, `GET /static/*` | S4 | The page |
| `GET /api/health` | S5a | 200 `{status, mode, commit}`, or 503 |
| `GET /api/catalog` | S2b | `{mode, mode_label, upload, free_text, limits, samples[{id, label}], questions[{id, text}]}` (questions from S3) |
| `POST /api/samples/{sample_id}/analysis` | S2b | `ReceiptResult`, recorded |
| `POST /api/receipts/analysis` (multipart `pdf`, optional `xml`) | S2c | `ReceiptResult`; local only |
| `POST /api/questions/{question_id}/answer` | S3 | `PolicyResult`, recorded |
| `POST /api/questions/answer` (JSON `{question}`) | S3 | `PolicyResult`; local only |

No route declares a query parameter, so a question in the URL is never read: it gets 405 or `invalid_request`.

### Results

```
ReceiptResult
  origin {code: recorded | live | not_called, label}      document_id (SHA-256)
  status accepted | needs_review                          receipt_reasons [{code, message}]
  fields [{name, label,
           read {value, evidence} | lines [{sat_code, concept, amount, evidence}],   # as the LLM returned them
           decision {status: accepted | in_review | absent, reasons [{code, message}]}}]
  capacity {status: calculated, amount_cents, loans_cents, cap_basis_points}
         | {status: withheld, reasons [{code, message}], fields [{name, label}]}    # no amount key
  model {model_id, prompt_version, input_tokens, output_tokens, latency_ms} | null

PolicyResult
  origin, question_id (SHA-256), outcome answered | not_in_policy | withheld
  message (the core constant) | null,  answer | null
  citations [{clause_number, clause_heading, clause_text, quote}]                   # only when answered
  model | null
```

`read` comes from `ReceiptAnalysis.extraction`, `decision` from `outcome.in_review(field)` and its findings, `capacity` from the core types. `origin` is `not_called` when `extraction` or `meta` is `None`, otherwise the pair of use cases that answered.

### Errors

| Code | Status | When |
|---|---|---|
| `invalid_request` | 422 | Framework validation, malformed body, missing file |
| `not_found`, `method_not_allowed` | 404, 405 | Framework HTTP errors |
| `unknown_item` | 404 | Id not in the catalog |
| `public_demo` | 403 | Upload or free text in public mode |
| `forbidden_request` | 403 | Local mode: foreign `Host` or missing header (D8) |
| `too_large`, `pdf_too_large`, `xml_too_large` | 413 | Byte limits; the message states them |
| `too_many_pages` | 422 | More than 5 pages |
| `question_length` | 422 | Not 1 to 300 characters, or only spaces (checked by the service, so the message states the limit) |
| `question_too_long_for_model` | 422 | `TextTooLong`: under 300 characters but at or over the 128 tokens of the embedding model; no call was made |
| `no_recording` | 409 | `RecordingMissing` or `VectorMissing` in local replay |
| `call_cap_reached`, `budget_reached` | 429 | `CallCapReached`, `SpendStopped` |
| `embedding_model_missing` | 503 | `EmbeddingModelUnavailable` in live |
| `live_call_failed` | 502 | Any other error type in a live route |
| `not_ready` | 503 | The self-check failed |
| `internal_error` | 500 | Anything else |

### Limits

`app/settings.py`: `MAX_PDF_BYTES = 5 * 1024 * 1024`, `MAX_PDF_PAGES = 5`, `MAX_XML_BYTES = 1024 * 1024`, `MAX_QUESTION_CHARS = 300`. Body cap of the upload route: both file limits plus 64 KB; of every other route: 16 KB. A file that PDFium cannot open has no page count and goes on to the use case, which returns the review result `unreadable_document` with origin `not_called`.

### Logging

Core loggers already log hashes, codes and counts. The API adds one line per request (D9) and the exception type of an unexpected error. `InMemoryAuditLog` gets `max_entries` (1,000) so a warm process does not grow.

## Page (S4)

- One page, two panels (receipt, policy question). Each result has two columns: "Lo que leyó el modelo" and "Lo que decidieron las reglas", with the origin label beside the heading.
- Copy: static headings and the three notices (synthetic data, fictitious policy, the capacity approves nothing) in `index.html`; everything that names a code in `app/labels.py`, sent by the API. `app.js` holds no copy.
- `app.js` builds nodes with `createElement` and `textContent` only. A test forbids `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` and `eval(` in it. Every response carries `Content-Security-Policy: default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`.
- Amounts: the API sends integer cents; the page formats them by splitting the digits (`280000` to `$2,800.00`), with no arithmetic.
- Local requests send the header of D8.

## Image (S5a)

| Stage | Does |
|---|---|
| `build` | Installs `uv`; `uv sync --locked --no-default-groups` into `/opt/venv` (runtime); a second environment with the group `eval` runs `python -m eval corpus` to generate the PDFs and XMLs |
| final | Copies `/opt/venv`, `app/`, the generated `data/synthetic/corpus/`, `policy/politica-credito.md`, `policy/questions.json`, `policy/embeddings.jsonl`, `recordings/extraction.jsonl`, `recordings/policy-answers.jsonl`; writes `COMMIT` from the build argument; copies the adapter with the line of the research (V); `CMD uvicorn app.api.public:app --host 0.0.0.0 --port 8080 --no-access-log` |

Not in the image: `eval/`, `tests/`, `tools/`, `openspec/`, `.git`, `.env*`, local notes, the ledger, the trial files, the groups `dev`, `eval`, `live` and `embed` (so no `anthropic`, `boto3`, `fastembed`, `onnxruntime` or `reportlab`).

`tools/container_smoke.py` (standard library only) has two checks: inside the container, the excluded paths and packages and the key patterns of `tools/secret_scan.py`; over HTTP, health with the expected commit, every sample and question marked recorded, and an upload refused with a key in the environment. `tools/secret_scan.py` also runs over `git ls-files` in the job `quality`.

## Infrastructure and deploy (S5b)

### Templates

| Template | Resources | Parameters |
|---|---|---|
| `infra/budget.yaml` | `AWS::Budgets::Budget`: monthly cost, USD 3, `ACTUAL` notifications by e-mail (V). A delayed notice, not a cap: the data is updated up to three times a day (V) | `AlertEmail` |
| `infra/bootstrap.yaml` | ECR repository with a lifecycle rule that keeps the last 3 images and a repository policy that lets `lambda.amazonaws.com` pull for this function (V + inference); the GitHub OIDC provider (conditional); the deploy role | `GitHubSubject`, `CreateOidcProvider`, `FunctionName` |
| `infra/app.yaml` | Log group (14 days); execution role; function (`PackageType: Image`, `x86_64`, no reserved concurrency); HTTP API, proxy integration, `$default` route and stage with `ThrottlingRateLimit: 2` and `ThrottlingBurstLimit: 10` (V); invoke permission for that API. Output `ApiUrl` | `ImageUri`, `FunctionName` |

No template holds an account number, a key or an environment secret; ARNs use pseudo-parameters.

### IAM

| Role | Trust | Statements |
|---|---|---|
| Deploy | The OIDC provider, with `aud = sts.amazonaws.com` and `sub = GitHubSubject` (one repository, one environment) | `ecr:GetAuthorizationToken` on `*`, with a comment: it cannot be limited to a resource (V). On the repository ARN: `ecr:BatchCheckLayerAvailability`, `InitiateLayerUpload`, `UploadLayerPart`, `CompleteLayerUpload`, `PutImage`, `BatchGetImage` (V), and `DescribeImages`, `GetDownloadUrlForLayer` to read its state. On the function ARN: `lambda:UpdateFunctionCode`, `GetFunction`, `GetFunctionConfiguration` (V) |
| Function | `lambda.amazonaws.com` | `logs:CreateLogStream`, `logs:PutLogEvents` on its own log group |

`GitHubSubject` is a parameter because this repository probably uses the immutable format, `repo:OWNER@OWNER-ID/REPO@REPO-ID:environment:demo` (P). The prefix is read with `gh api repos/{owner}/{repo}/actions/oidc/customization/sub` (V). The first step of the workflow prints the `sub` claim of its own token (U), so a mismatch is diagnosed in one run. N: whether `UpdateFunctionCode` needs the ECR read actions on the caller; they are granted.

### Bootstrap: what the user does

| # | Where | Action |
|---|---|---|
| 0 | AWS console, by the end of 2026-12-31 | Sign in, check the payment method, create the stack `nomina-demo-budget` from `infra/budget.yaml`. Record the date in `gates.md`. This is gate 1 |
| 1 | GitHub | Environment `demo`: deployment branches `main` and `release/*`, the owner as required reviewer |
| 2 | Terminal | Read the subject prefix with the `gh api` call above |
| 3 | AWS console, after approving the creation of resources | Stack `nomina-demo-bootstrap` from `infra/bootstrap.yaml`. Copy the output `DeployRoleArn` |
| 4 | GitHub | Environment secret `AWS_DEPLOY_ROLE_ARN` (masked in logs), variable `AWS_REGION` |
| 5 | Git | Push `release/0.3.0`. Run 1 pushes the image, finds no function, writes the image URI in its summary and fails by design |
| 6 | AWS console | Stack `nomina-demo-app` from `infra/app.yaml` with that `ImageUri`. Copy the output `ApiUrl` |
| 7 | GitHub | Variable `DEMO_URL`; re-run the job. Green means gate 2 is met |

Three stacks, one environment, two runs. Run 1 cannot be green: the spec lets the workflow succeed only after the public URL is verified.

### Workflow steps

Print the subject; assume the role; log in to ECR; `docker buildx build --platform linux/amd64 --provenance=false --sbom=false --push` with the commit as tag (one architecture and no attestations, V); read the digest; `update-function-code` with the digest (always called, because Lambda resolves a tag once, V); wait until updated; run `tools/container_smoke.py` against `DEMO_URL` with the commit, one sample, one question and a refused upload; write the image size and the duration of the first request in the summary. Untrusted values reach `run:` steps through `env:`, as in `ci.yml`. Actions are pinned by commit.

### First deploy and Gitflow

A `workflow_dispatch` workflow must be on `main` before it can be run by hand (V), and `main` changes only through `release/*` and `hotfix/*`.

**Design**: the workflow also runs on a push to `release/**`. The first deploy comes from `release/0.3.0`, cut from `develop` on 2027-01-02 once S5b is merged. `main` is not touched before the release. After the tag, one manual run from `main` deploys the tagged commit. Measurements and the final README claims are committed on the release branch and reach `develop` with the back-merge.

**Assumption (U)**: a push-triggered workflow runs from the file of the pushed branch, as `ci.yml` does on `develop`. Run 1 proves it.

**Effect on the 14:00 gate**: S5b must be merged and the release branch cut early on 2027-01-02, with steps 1 to 4 done before the push, because gate 2 is at 14:00 that day (amendment 12). The original plan left four hours for OIDC, ECR and API problems; that margin is no longer there. The release branch is cut on the day of the release, not a day earlier.

If the assumption fails, no option keeps both rules as intended; see Open Questions.

### Zip fallback: real cost

A function cannot change between Image and Zip in place, and a named function cannot be replaced by CloudFormation (V). The zip path is therefore: delete the stack `nomina-demo-app`; create it again from a zip variant (`PackageType: Zip`, an inline placeholder, so no bucket); a new function and a **new URL**; a Mangum handler (payload v2 only P); a zip build in the workflow; an update of `nomina-demo-bootstrap` that removes the ECR statements, after the images and the repository are deleted. Forecast: 110 to 160 lines, one PR and three console operations, in the four hours between the two gates. The confirmed order is kept, but the path fits only when the cause is known to be the image or the registry at 14:00. S5a tests the image in CI beforehand, so that cause is the least likely one.

## Static fallback (S5')

`python -m app.api.export <dir>` builds the public service and writes the page, `catalog.json` and one JSON per listed item through the same presenters. It replaces the notice "the rules run on each request" with "computed on <date>; nothing runs on a server" and marks the page as static, so `app.js` reads files with `GET`. `pages.yml` generates the corpus, exports, and publishes with the Pages actions (V), on the same triggers as D24. About 115 to 140 lines.

## Data Flow

    browser --POST--> body cap --> route --> DemoService
                                               | sample or listed id --> replay use cases
                                               | upload, free text: public  --> 403
                                               |                    replay  --> replay use cases (committed vectors)
                                               |                    live    --> live use cases --> SpendGuard --> Anthropic
                                               v
                AnalyzeReceipt / AnswerPolicyQuestion  (reader, rules, capacity, citation checks: every request)
                                               v
                presenter + labels --> ReceiptResult | PolicyResult        AnalysisFailed | AnswerFailed --> error table

    SpendGuard.reserve: lock, re-read ledger, cap (91 calls), budget (USD 5), append, write. settle: lock, re-read, replace own entry.

## File Changes

Forecasts count changed lines of production files (`app/`, `eval/`, `tools/`, `infra/`, workflows, `Dockerfile`, HTML, CSS, JS, documents); tests and `uv.lock` are excluded.

| Slice | Files | Forecast | Split point if it passes 400 |
|---|---|---:|---|
| S5-0 | Create `infra/budget.yaml`, `openspec/changes/m3-api-deploy/gates.md`. With the planning PR | ~30 | - |
| S1 | Rename `eval/wiring.py` to `app/composition.py` and modify; create the thin `eval/wiring.py`, `app/labels.py`, `tests/architecture/test_app_imports.py`; modify `eval/runner.py`, `eval/policy_questions.py`, `eval/table.py`, `eval/corpus/build.py`, `app/settings.py`, patch targets in tests; amend `AGENTS.md`, `openspec/config.yaml`, `README.md` | 230-280 | The three documents in their own PR |
| S2a | Create `app/api/__init__.py`, `schemas.py`, `presenters.py`; modify `app/labels.py`, `app/settings.py` (samples, limits), `pdf_text_reader.py` (lock) | 200-230 | - |
| S2b | Create `app/api/errors.py`, `service.py`, `app.py`, `config.py` (`Mode`); modify `pyproject.toml`, `in_memory_audit_log.py` | 190-220 | `errors.py` first |
| S2c | Create `app/api/__main__.py`, `limits.py`; modify `config.py`, `service.py`, `app.py`, `errors.py`, `labels.py`, `pdf_text_reader.py` (`page_count`) | 180-210 | - |
| S3 | Modify `spend_guard.py`, `app/settings.py`, `app/composition.py`, `schemas.py`, `presenters.py`, `service.py`, `app.py`, `errors.py`, `labels.py`, `config.py`, `__main__.py` | 220-260 | The guard (lock, re-read, cap) first; it depends on no other slice |
| S4a | Create `app/api/static/index.html`, `local-controls.html`, `app.js`; modify `app.py` (page, static files, CSP) | 290-320 | The policy panel in its own PR |
| S4b | Create `app/api/static/app.css` | 80-100 | - |
| S5a | Create `Dockerfile`, `.dockerignore`, `app/api/public.py`, `tools/container_smoke.py`, `tools/secret_scan.py`; modify `service.py`, `app.py` (self-check, health), `.gitignore`, `ci.yml` | 200-240 | The two tools first |
| S5b | Create `infra/bootstrap.yaml`, `infra/app.yaml`, `.github/workflows/deploy.yml`; modify `pyproject.toml` | 250-290 | Templates, then workflow |
| Zip | See "Zip fallback" | 110-160 | - |
| S5' | Create `app/api/export.py`, `.github/workflows/pages.yml`; modify `app.js`, `index.html` | 115-140 | - |

Cut line (S1 to S4): about 1,400 to 1,600 lines, against 870 to 1,230 in the proposal. Merges for the user: 12 with S5 as a container (planning, S1, S2a, S2b, S2c, S3, S4a, S4b, S5a, S5b, release, back-merge), against 9 in the proposal.

## Interfaces / Contracts

```python
# app/composition.py (new or changed)
def load_policy(data_dir: Path) -> tuple[Passage, ...]: ...
def receipt_analysis(extractor: FieldExtractor) -> AnalyzeReceipt: ...
def spend_guard(data_dir: Path, approval: Approval) -> SpendGuard: ...          # passes MAX_LEDGER_CALLS
def anthropic_extractor(guard: SpendGuard) -> AnthropicExtractor: ...           # bare: records nothing
def anthropic_answer_writer(guard: SpendGuard, provider: Provider) -> AnthropicAnswerWriter: ...

# app/infrastructure/spend_guard.py
class CallCapReached(SpendStopped): ...
class SpendGuard:
    def __init__(self, ledger: Path, prices: Mapping[str, TokenPrice], budget_micro_usd: int,
                 budget_alert: str, now: Callable[[], datetime] = _utc_now,
                 max_calls: int | None = None) -> None: ...

# app/infrastructure/pdf_text_reader.py
def page_count(content: bytes) -> int | None: ...                               # None: not a readable PDF

# app/api
class Mode(StrEnum): PUBLIC = "public"; LOCAL_REPLAY = "local_replay"; LOCAL_LIVE = "local_live"
def demo_config(local: bool, live: bool, host: str, environment: Mapping[str, str]) -> DemoConfig: ...
class DemoService:                                                              # no FastAPI import
    def analyze_sample(self, sample_id: str) -> tuple[ReceiptAnalysis, Origin]: ...
    def analyze_upload(self, pdf: bytes, xml: bytes | None) -> tuple[ReceiptAnalysis, Origin]: ...
    def answer_listed(self, question_id: str) -> tuple[PolicyAnswer, Origin]: ...
    def answer_free(self, question: str) -> tuple[PolicyAnswer, Origin]: ...
    def self_check(self) -> None: ...                                           # raises when a listed item fails
def create_app(service: DemoService | None, mode: Mode, commit: str) -> FastAPI: ...   # None: every /api route is 503
```

## Testing Strategy

No test needs AWS, a key or the network. API tests build the app on a temporary copy of the committed data, with samples rendered by `eval/corpus`, because CI runs the tests before it generates the corpus. Strict TDD: the test of each row is written first.

| Slice | Scenarios | Kind |
|---|---|---|
| S1 | Results after the move | `eval run --check` in CI; existing tests with unchanged assertions; architecture test: no module of `app/` imports `eval` |
| S2a | Clean receipt, Altered net pay, Only the XML shows the difference, Field without evidence | Unit, presenters over real analyses and a `FakeExtractor`. Every `ReviewReason`, `IdentifierProblem`, `WithheldReason` and `FieldName` has a label; a withheld capacity has no amount key |
| S2b | Every listed item (samples), Unknown id, Invalid request with personal data, Unexpected error, Question in the URL, Several receipts at once, Origin in the API (recorded, not called) | HTTP tests with the test client; `caplog` and captured stderr for the canary RFC `ZUQX850230AB4`; 20 concurrent requests through `httpx.AsyncClient` on the ASGI app |
| S2c | Nothing configured, Local mode on another address, Receipt without a recording, PDF over a limit, Image instead of a PDF, cross-site refusal (D8) | Unit for `demo_config`; HTTP tests; the temporary directory is listed before and after an upload |
| S3 | Live calls in public mode, One confirmation missing, Checked citation, Not in the policy and withheld, New question in replay, Question over the limit, question too long for the model, Provider does not respond, Embedding model missing, Live calls and the recordings, the three cap scenarios, Origin (live) | Unit for `SpendGuard`: cap at 91, two threads for the last call, a second guard appending between `reserve` and `settle`. HTTP tests in live mode with `StubMessagesClient`, `StubEmbeddingModel`, a raising client and a temporary ledger; the data directory is hashed before and after. The withheld case uses a recording built by the test |
| S4 | Public page | HTTP test on the served HTML (no file input, no text area; notices present) and on the catalog; text test of `app.js` (D18); CSP header |
| S4 | Origin on the page, Failed rule, Amount, Markup in a value | Manual, desktop and phone, written in the verify report |
| S5a | Excluded contents, No credential, Mode cannot be widened by a key, Container in CI, Image that cannot answer, Valid data, Damaged data | Job `image` of `ci.yml`. Unit: the smoke script fails on a failed health check or an empty list; the self-check fails without the samples and with a damaged recording file; the secret scan finds a canary built at run time |
| S5b | Deployment definition, Role permissions | Unit over the parsed templates (PyYAML with a constructor for the CloudFormation tags): throttle, retention, no forbidden resource type, no 12-digit number, the exact set of statements and trust conditions, `*` only on the commented statement |
| S5b | Another version answers | Unit: the smoke script fails on another commit |
| S5b | Workflow outside the environment, No stored key, Alert first, Abandoned path, Public URL, Measurements, Gate not met | Manual, written in `gates.md` and in the verify report |
| S5' | Same results, Label of the static site | Unit: the export compared with the public app, and the text of the exported page |
| Release | S5 does not ship, Cut services | Text tests of the README and `AGENTS.md` in `test_readme_statements.py`; the material outside the repository is manual |

Gates on every PR: `ruff format --check`, `ruff check`, strict `mypy`, `pytest` with 90% coverage of `app/core` (no core code is added), `eval run --check`.

## Threat Matrix

| Boundary | Applicability | Design response |
|---|---|---|
| Documentation-like paths | N/A: nothing classifies a file as executable | - |
| Git repository selection | N/A: the workflows use the checkout of the triggering ref | - |
| Commit state | N/A: no workflow commits | - |
| Push state | N/A: no workflow pushes a ref. The deploy is triggered by a push, and its authority is the environment rule plus the `sub` condition, not the ref name | Manual scenario "Workflow outside the protected environment" |
| PR commands | N/A: none | - |

## Migration / Rollout

No data migration. Slices are stacked in the order of the table; S3's guard and S5a's tools can start early. Rollback as in the proposal. `gates.md` records each gate with its date, result and reason. `AGENTS.md` gets the proposal's amendments in S1 and its Milestone 3 rows at the release; new commands enter its table only after they have been run.

## Spec issues

The ten amendments were accepted by the user on 2026-12-30 and are applied in the specs.

| # | Spec | Issue | Amendment |
|---|---|---|---|
| 1 | `demo-deploy`, Limited public endpoint: "MUST NOT create storage" | The container path creates an ECR repository | "MUST NOT create storage for uploads or results (no S3 bucket)" |
| 2 | `demo-deploy`, Verified deployment | The first run of a new deployment cannot be green: the function does not exist until the image does | Add: "the first run may stop, as failed, after it publishes the image" |
| 3 | `demo-deploy`, Paths and gates, zip row | The zip is a new function and a new URL, not a change of the deployed one | State it, and add: "taken only when the cause is established at 17:00; otherwise GitHub Pages" (user decision) |
| 4 | `demo-deploy`, Cost guard: "confirmed recipient" | The research does not say that an e-mail recipient of a budget is confirmed | "with the user's own address as recipient" |
| 5 | `demo-app`, Input limits | A question within 300 characters can exceed what the embedding model reads | Add the row and a scenario: 4xx naming that cause, no real call |
| 6 | `demo-app`, Cap of 30 live calls | "Simultaneous" is met inside the app; two processes writing in the same instant are not covered. The cap also stops `eval record` at ledger call 91 | Say "simultaneous requests to the app", and name the effect on the commands |
| 7 | `demo-app`, Approved live calls: causes told apart | The use cases keep only the type of an error, so any unknown error in a live route is reported as a failed call | "the provider does not respond or the call fails for another reason" |
| 8 | `demo-app`, Policy result, withheld scenario | The published recordings have 12 of 12 valid citations, so no listed question shows a quote that is not in its clause | Mark the scenario as using a recording built by the test |
| 9 | `demo-deploy`, Least-privilege roles | Lambda pulls the image through a repository policy for the Lambda service, which is not a role of the table | Add that grant to the table |
| 10 | `demo-app`, Requests leave no data behind | The framework may write an upload over 1 MB to a temporary file during the request and remove it at the end (U). The spec says "after the response", which holds | State that the requirement holds after the response |

Amendment 11 was accepted by the user on 2026-12-30, at gate 1, and is applied in the spec.

| # | Spec | Issue | Amendment |
|---|---|---|---|
| 11 | `demo-deploy`, Cost guard: "USD 1 a month" | The budget covers the whole account, which already spent USD 1.19 in December 2026 on resources that are not of this project. The alert at USD 1 had fired before the demo created anything | "USD 3 a month": that spend plus a margin for the demo. A budget filtered by a cost allocation tag was not taken: the tag can take a day to become usable |

Amendment 12 was accepted by the user on 2027-01-01, at about 23:00 (UTC-6), and is applied in the spec.

| # | Spec | Issue | Amendment |
|---|---|---|---|
| 12 | `demo-deploy`, Paths and gates, gates 2 and 3; Verified deployment, date of the release branch | The dates of gate 2 (2027-01-01, 17:00) and gate 3 (end of 2027-01-01) could not be met: S5b was not merged and both gates were undecided. The cut order of `tasks.md` would have cut S5b; the user chose to attempt it | Gate 2 by 2027-01-02, 14:00; gate 3 by 2027-01-02, 18:00; `release/0.3.0` cut on 2027-01-02. The conditions and the next paths do not change: if gate 2 is not met at 14:00, zip only when the cause is established by then as the image or its registry, otherwise GitHub Pages, and the AWS resources that are not used are deleted |

Amendment 13 was accepted by the user on 2027-01-02 (UTC-6), and is applied in the spec.

| # | Spec | Issue | Amendment |
|---|---|---|---|
| 13 | `demo-deploy`, Least-privilege roles: "No role may [...] create or delete resources" | The table of the same requirement lets the function write its own logs, which needs `logs:CreateLogStream`, so the two contradicted each other. Found by the independent verification of S5b | One exception: the function role may create log streams inside its own log group, and nothing else. Every other creation stays forbidden. `infra/app.yaml` does not change: it already had that limit |

## Open Questions

**Confirmed by the user on 2026-12-30**

- [x] **First deploy** (D24): the push trigger on `release/**`, with `release/0.3.0` cut on 2027-01-02 (2027-01-01 until amendment 12). It rests on the assumption of "First deploy and Gitflow", which run 1 proves. Alternatives if the assumption fails, which still need the user's choice: (a) a `hotfix/*` pull request that adds only the workflow to `main`, which `tools/branch_policy.py` allows but which is not a fix of a release, plus two merges; (b) release v0.3.0 on 2027-01-02 without deployment claims, deploy from `main`, then v0.3.1 for the claims; (c) deploy after the release on 2027-01-02, which moves both AWS gates by a day.
- [x] **Zip rule** (Spec issue 3): the zip is taken only when the cause is established at 14:00 on 2027-01-02 (17:00 on 2027-01-01 until amendment 12) as the image or the registry; otherwise GitHub Pages.
- [x] **Number of PRs**: S2 is split in three (S2a, S2b, S2c); S4 is one PR with a size exception; 11 merges. This replaces the S4 split of D26 and, in "File Changes", the separate PRs of S4a and S4b and the count of 12 merges.
- [x] **Budget**: USD 3 a month (USD 1 until Spec issue 11), with the user's own address as recipient, applied from `infra/budget.yaml` on 2026-12-31 (it also proves that the account can create a stack). The address is a parameter and is never committed.

**Technical, settled in their slice**

- [ ] S2b: the catch-all middleware keeps the traceback out of the server log (D9, U).
- [ ] S2b: the sample ids of D17 give the expected results with the committed recordings.
- [ ] S2c: the body cap acts before the framework reads the form (D10, U).
- [ ] S3: whether any listed question has a withheld outcome to show on the page.
- [ ] S5a: base image reference and digest; the adapter reaching the app on the container's loopback; image size.
- [ ] S5b: the action that assumes the role and its pin; the AWS CLI on the runner; the IAM acknowledgement of the console; the account's concurrency quota (`aws lambda get-account-settings`); the cold start.
- [ ] Region: `us-east-1` is assumed; it is the region where the user creates the stacks.
