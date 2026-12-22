# Proposal: Extraction, Validation and Metrics (Milestone 1)

## Intent

Prove "the LLM reads, the rules decide" with measured results. Serves AGENTS.md Milestone 1, **due 2026-12-27**.

## Scope

### In Scope
- S0 bootstrap; S1 toolchain, CI, Gitflow
- S2–S4 validators, receipt rules, capacity, ports, use case
- S5–S6 synthetic CFDI + `nomina12` corpus, digital PDF reader
- S7 Bedrock adapter, record/replay
- S8 metrics table, CLI, README
- S9 extra layouts, skewed scans, local OCR

**Cut**: drop S9 first. S8 is presentable; its README must say "digital PDFs only".

### Out of Scope
- M2: RAG. M3: API, Textract, deployment, OIDC
- AGENTS.md exclusions

## Capabilities

### New Capabilities
- `delivery-pipeline`: toolchain, Gitflow, CI gates
- `receipt-validation`: money, identifiers, net pay, period, evidence, XML comparison, review outcome
- `discount-capacity`: loan classification, formula, withheld results
- `synthetic-corpus`: identities, XML ground truth, layouts
- `document-reading`: PDF text, local OCR
- `receipt-extraction`: schema mapping, evidence, record/replay, spending guard
- `extraction-evaluation`: metrics, table, CLI

### Modified Capabilities
None

## Approach

| Topic | Confirmed decision |
|---|---|
| Capacity | `max(0, round(cap × (net + loans)) − loans)`; per pay period; integer cents; half away from zero |
| Cap | 4000 basis points; invented, illustrative |
| Loans | Codes 009, 010, 011; 004 by fixed keyword list |
| No capacity | Required field in review, or extraordinary payroll |
| Identities | Impossible birth dates, invented surnames and employers; validators accept impossible dates; README explains |
| Bedrock | Approved run, recorded; replays need no AWS |
| Design | Hexagonal, SOLID, Protocol ports, domain tests first |
| Delivery | One PR per slice into `develop`, ≤400 lines |

**Verify in spec**: net = earnings + other payments − deductions, against the SAT guide. If confirmed, correct AGENTS.md.

## Affected Areas

| Area | Impact |
|---|---|
| `app/core/`, `app/infrastructure/` | New |
| `eval/`, `data/synthetic/`, `tests/` | New |
| `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml`, `README.md` | New |
| `AGENTS.md` | Modified: Gitflow, local readers, API in M3 |
| `openspec/config.yaml`, `.gitignore` | Modified |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Deadline slips | High | Cut S9 |
| S9 or prompt changes need another paid run | High | New approval, within USD 5 |
| Layout-specific accuracy | Med | State corpus limits in README |
| OCR weak on Spanish | Med | S9 is optional |
| Bedrock access not granted | Med | Another provider behind the same port; README says so |

## Rollback Plan

- Revert slice PRs on `develop`, newest first; `main` changes only through releases.
- Bad recording: restore the previous recording and table together.
- No cloud resources to remove except the budget alert.

## Dependencies

- User: public repository (branch protection), Bedrock access, run approval
- AWS budget alert before the first call
- Python 3.12 and uv installed

## Success Criteria

- [ ] CI passes without AWS credentials
- [ ] One command regenerates the README table from recordings
- [ ] Table shows per-field accuracy, review share, **wrong values not sent to review**, cost and latency
- [ ] Every accepted field has evidence
- [ ] 30–50 synthetic receipts
- [ ] Bedrock spend ≤ USD 5
