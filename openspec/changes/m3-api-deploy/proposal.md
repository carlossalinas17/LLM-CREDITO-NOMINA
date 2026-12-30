# Proposal: Demo API, Page and Deploy (Milestone 3)

## Intent

Show "the LLM reads, the rules decide" in a browser, not only on the command line. Serves AGENTS.md Milestone 3, **due 2027-01-02**.

## Scope

### In Scope
- S1 composition moves from `eval/` to `app/`, with the same results
- S2 receipt analysis over HTTP: samples, local upload (PDF, optional XML), limits, Spanish labels, clear errors
- S3 policy questions over HTTP, and the local live mode
- S4 one page in Spanish: what the LLM read beside what the rules decided; "recorded" or "live" always visible
- **Cut line**: S1 to S4, video, README, portfolio page, release v0.3.0
- S5, time-boxed: S5a container image, S5b deploy to Lambda, or a fallback

**If time runs out**, cut S5 first, then the live mode, then the styling. Without S4, v0.2.0 stays presentable.

### Out of Scope
- S6 Textract and scans: the first next step in the README
- S7 S3 and DynamoDB: a next step
- Upload, free text or paid calls in the public demo; AGENTS.md exclusions

## Capabilities

### New Capabilities
- `demo-app`: API and page, replay and live modes, limits, errors, live-call cap
- `demo-deploy`: image, public restrictions, IAM, deploy workflow, cost guards, fallbacks

### Modified Capabilities
None: Milestones 1 and 2 are not archived, so `openspec/specs/` does not exist. `ci.yml` stays the single credential-free workflow that `delivery-pipeline` requires.

## Approach

**Confirmed by the user on 2026-12-30**: AWS administrator access and a cost of about zero (stated, not yet checked in the account); no Textract or scans; public demo in replay only; public page with samples and listed questions only; the container image is built before a zip; at most 30 live calls on the same ledger, each run approved when it happens. The rest comes from the exploration or is the proposer's.

| Topic | Decision |
|---|---|
| Modes | Replay by default. The public mode refuses uploads and free text on the server, not only in the page |
| Live | Author's machine only, with the two existing confirmations and the author's key. `SpendGuard` limits money, not calls, so S3 adds the 30-call cap |
| Recordings | Live calls count in the ledger but never write to the published recordings |
| Known traps | PDFium behind a lock; a missing recording is a clear message, not a 500; error bodies never repeat the input |
| Files | Nothing uploaded is stored |

### S5: container on Lambda

What the container adds over a zip: a Dockerfile, an image build in CI, an ECR repository, more deploy-role permissions than `lambda:UpdateFunctionCode`, and ECR storage cost.

- **S5a needs no AWS.** CI builds the image and starts it without credentials. It holds the base dependencies, FastAPI, the page, policy, vectors, recordings and samples; the PDFs are git-ignored, so a build stage generates them. No key, no `live` or `embed` group.
- **S5b**: a CloudFormation template that the user applies (ECR, function, HTTP API with throttling, log retention, OIDC, roles) and a separate deploy workflow.

**Not verified; design must check**: ECR price and the exact ECR actions of the role; which image formats and registries Lambda accepts; whether the image must exist before the function, so the stack needs two steps; whether a function can change from image to zip; the repository's OIDC `sub` format; the account's concurrency; whether a manual workflow must first be on `main`, which would delay the first deploy to the release. **To measure**: image size and cold start.

**Go or no-go** (dates proposed here)

| By | Condition | Otherwise |
|---|---|---|
| End of 2026-12-31 | Sign-in, payment method and budget alert confirmed in the account | S5' |
| 2027-01-01, 17:00 | The image answers through its public URL | Zip if the image or ECR is the cause; S5' if it is the account, OIDC or the API |
| End of 2027-01-01 | Any AWS path answers | S5' |

S5' publishes the same page on GitHub Pages with results replayed at build time, labelled so. The video is recorded before S5b.

### PR split

Forecast of changed production lines (HTML, YAML and JS included, tests excluded). Limit: 400 per PR.

| PR | Lines | Needs |
|---|---:|---|
| S1 | 290-350, about 200 of them moved code | - |
| S2 | 220-320 | S1 |
| S3 | 110-180 | S1; reuses S2's error handling |
| S4 | 250-380 | S2, S3 |
| S5a | 60-110 | S4 |
| S5b | 180-270 | S5a, go |
| Zip, or S5' | 40-80, or 80-130 | A no-go |

Milestone 2 slices ran up to 50% over forecast. At that rate S1, S2, S4 and S5b pass 400, so tasks must name a split point for each. With planning, release and back-merge, the user has 9 merges if S5 ships as a container, before any split or fallback.

### AGENTS.md amendments

| Statement | Change | When |
|---|---|---|
| Flow 1, "as PDF or image" | PDF only; upload only locally | S1 |
| Flow 2, "Textract from Milestone 3" | PDF text layer; Textract is a next step | S1 |
| Corpus, "several layouts, some rendered as skewed scans" | One layout, no scans; the rest are next steps | S1 |
| Rows "Document reading" ("then local OCR"), "OCR, Milestone 3", "Files", "Audit log" | Not built; next steps. The audit log is in memory | S1 |
| "file storage arrives in Milestone 3"; layout, "later textract, s3, dynamodb" | Removed | S1 |
| Cost guard, "before the first Bedrock or Textract call" | Before any AWS resource is created | S1 |
| "Note for Milestone 3" (embedding runtime in the image) | Only a public live mode would need it | S1 |
| Milestone 3 row; row "API (Milestone 3)"; "Deployment arrives in Milestone 3" | What really shipped: container, zip or no AWS | Release |

`openspec/config.yaml` (state, planned cloud) and the README (status, next steps) follow.

**Open, for the user**
- The fallback order container, zip, GitHub Pages is the proposer's reading, not a user decision.
- HTTP API (recommended, for its throttling) or function URL.
- Later, at the time: approval to create AWS resources, and of each paid run.

## Affected Areas

| Area | Impact |
|---|---|
| `app/api/`, composition module in `app/` | New |
| `eval/wiring.py`, `eval/runner.py`, `eval/policy_questions.py`, `eval/table.py` | Modified: builders, `load_policy` and labels move to `app/` |
| `app/settings.py`, `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` | Modified |
| `Dockerfile`, `infra/`, `.github/workflows/deploy.yml` | New, S5 only |
| `AGENTS.md`, `README.md`, `openspec/config.yaml` | Modified |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| AWS setup from zero over a holiday | High | Gate on 2026-12-31; the cut line needs no AWS |
| Container debugging uses up S5 | Med | S5a tested without AWS; gate on 2027-01-01 |
| Merges delay the chain | Med | Stack the next slice; no extra PRs |
| Replay looks fake | Med | Label on the page; one live question in the video |
| Page takes too long | Med | One page, no framework; the forecast is a limit |
| Traffic cost | Low | Throttling, budget alert, no paid call from the server |

## Rollback Plan

- Revert slice PRs on `develop`, newest first; `main` changes only through releases.
- Revert S1 if the published results change.
- Deploy: return to the previous image; to stop it, delete the stack and the ECR images.
- The ledger is never rolled back.

## Dependencies

- User: AWS check by 2026-12-31, merges, approvals, video
- Anthropic API credit, for live mode only

## Success Criteria

- [ ] CI passes without credentials and the published results do not change
- [ ] A clean receipt shows values, evidence and capacity; an altered one shows the failed rule and no capacity
- [ ] An answer shows its checked citation; "not in the policy" and withheld stay distinct
- [ ] The public mode rejects uploads and free text, holds no key and cannot make a paid call
- [ ] Amounts stay in integer cents; logs hold only ids, counts and exception types
- [ ] At most 30 live calls; total ledger ≤ USD 5
- [ ] If S5 ships: least-privilege roles, budget alert set first, image size and cold start measured
- [ ] No document claims "deployed on AWS" unless it is
- [ ] v0.3.0 and the video ready by 2027-01-02
