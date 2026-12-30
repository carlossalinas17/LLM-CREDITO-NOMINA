# Tasks: Extraction, Validation and Metrics (Milestone 1)

Change `m1-extraction-validation`, due 2026-12-27. Slice ids, dependencies and line forecasts come from `design.md`; no slice is re-ordered or re-sliced. Review workload is high and a decision is open before apply: see the forecast at the end.

## Conventions

- Spec keys: DP delivery-pipeline, RV receipt-validation, DC discount-capacity, SC synthetic-corpus, DR document-reading, RE receipt-extraction, EV extraction-evaluation. Scenario names are in parentheses.
- RED: write the test, run it, see it fail for the expected reason. GREEN: minimum code to pass; it satisfies the requirements of the RED tasks above it. REFACTOR: clean up with tests green.
- Tags: (user) only the user can do it. BLOCKED ON USER APPROVAL: real model call or spend.
- **GATE**: run `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` and `uv run pytest` (includes the `app/core` coverage gate) and read every output. Then confirm the diff is at most 400 changed lines, not counting `uv.lock`, generated corpus files, `manifest.json`, recordings or the ledger. These commands are planned until task 1.8 verifies them.
- **SHIP**: one Conventional Commit with no AI attribution or co-author trailers; push the slice branch; open the PR into `develop` with the commit message as title (DP "Commit messages and release tag": Squashed feature commit). The body states start, end, dependencies, follow-ups, out of scope, a dependency diagram with this PR marked, focused test and harness results, and the rollback boundary. The user squash-merges. Commit and push need the user's request (`CLAUDE.md`); if the active `gh` account cannot act, the user opens the PR.

## Order and parallelism

```
S0 - S1 - S2 -+- S3a -+- S3b -+
              |       +- S4a -+- S4c - S7a --+
              |       +- S4b -+              +- S7b - S7d - S8a - S8b - release | cut | S9a - S9b
              +- S5a ---- S6a ---- S6b ------+
Extra edges: S4a -> S6a; S3b -> S5b; S5a -> S5b; S5b -> S8a
```

- Tasks inside a slice are sequential.
- After S2 the domain chain (S3a to S4c) and the corpus chain (S5a to S6b) advance in parallel, with two links: S6a needs S4a, and S5b needs S3b. They meet at S7b.
- S3b, S4a and S4b do not depend on each other.
- One writer works at a time. "Parallel" means the order is free, so a PR waiting for review does not stop the work.

## Phase 1: Foundation

### S0: Bootstrap (no PR)

- [x] 0.1 Install uv, then Python 3.12 with `uv python install 3.12`; verify both versions.
- [x] 0.2 Confirm `git config --local user.email` is the personal address already set. Check the effective `user.name`; if it is not the intended public author name, ask before setting it with `--local`. Never change global git config.
- [x] 0.3 (user) Check that `AGENTS.md` (read-only), `CLAUDE.md` (read-only) and `openspec/` (read-only) hold nothing that must stay private: the repository will be public.
- [x] 0.4 On the user's request, commit those files and `.gitignore` (read-only) on main (`chore: bootstrap project documentation and SDD artifacts`) and push. If the push is rejected, stop and report; never switch the `gh` account unasked.
- [x] 0.5 Create develop from main and push it.
- [ ] 0.6 (user) GitHub settings: make the repository public and set develop as the default branch.
- [ ] 0.7 (user) Rulesets for main and develop: PR required with 0 approvals, no force push or deletion. main allows merge commits only; develop allows squash, plus merge commits for the release back-merge (open item: per-branch merge methods).
- [ ] 0.8 (user) Start the long-lead AWS prerequisites today, without calling Bedrock: payment method, Marketplace Subscribe, Unsubscribe and ViewSubscriptions permissions, local profile, budget alert.

### S1: Toolchain, CI, Gitflow (~300) | needs S0 | feat/s1-toolchain

- [x] 1.1 Create `pyproject.toml` (Python >=3.12,<3.13; dev group; ruff E,F,I,B,UP,SIM,RUF at 100; mypy strict; branch coverage on `app/core` with fail-under 90; markers live and ocr deselected; repository root on the test path), `.python-version`, `uv.lock`; extend `.gitignore`.
- [x] 1.2 RED then GREEN: `tests/test_smoke.py` (imports app.core, Python 3.12), `app/__init__.py`, `app/core/__init__.py`; DP "Reproducible toolchain" (Clean install). Open item: observe the coverage gate on zero statements and settle the config.
- [x] 1.3 RED `tests/unit/tools/test_branch_policy.py`: DP "Gitflow branches" (Release targets main, Feature targets main); threat matrix: hotfix allowed, xrelease/1 denied, release/$(id) stays literal text, any head into develop allowed.
- [x] 1.4 GREEN `tools/branch_policy.py`: `is_allowed(base, head)`, deny by default, refs read from environment variables.
- [x] 1.5 RED then GREEN `tests/architecture/test_core_imports.py`: `app/core` imports only the standard library and app.core (D11); first prove the checker flags a synthetic violation.
- [x] 1.6 Create `.github/workflows/ci.yml`: PRs and pushes on develop and main, `contents: read`, actions pinned by SHA, no secrets, no pull_request_target; jobs branch-policy (head ref through env) and quality (locked sync, format, lint, mypy, pytest). DP "Single credential-free workflow" (Pull request to develop), DP "Quality gates" (All checks pass).
- [x] 1.7 Prove the gates fail, then revert: a dependency missing from the lock (DP "Reproducible toolchain": Lock file out of date) and core coverage under 90% (DP "Quality gates": Coverage below the gate).
- [x] 1.8 Run the four GATE commands, read the output, then record the verified test, lint and type-check commands in `openspec/config.yaml` and `AGENTS.md`.
- [x] 1.9 Update `AGENTS.md`: Gitflow conventions; net pay = earnings + other payments - deductions; local readers in Milestone 1; API moved to Milestone 3; SOLID, TDD, SDD and CI/CD notes.
- [x] 1.10 GATE; SHIP `chore: set up toolchain, CI and Gitflow`.
- [ ] 1.11 (user) Add branch-policy and quality as required checks in both rulesets; confirm with a throwaway PR that feat to main is blocked (DP "Gitflow branches": Feature targets main).

## Phase 2: Domain

### S2: Money and identifiers (~320) | needs S1 | feat/s2-money-identifiers

- [x] 2.1 Open item: find an authoritative source for the RFC mod 11 character table and compute the test vectors by hand.
- [x] 2.2 RED `tests/unit/core/test_money.py`: RV "Amounts in integer cents" (Printed amount, Ambiguous amount); three decimals and signs rejected; `times_basis_points` rounds half away from zero, negative ties included.
- [x] 2.3 GREEN `app/core/money.py`: `Money(cents)`, exact `from_text`, integer `times_basis_points`; no floats.
- [x] 2.4 RED `tests/unit/core/test_identifiers.py`: RV "RFC validation" (Impossible date, Wrong check digit), RV "CURP format validation" (Impossible date, Month outside the pattern).
- [x] 2.5 GREEN `app/core/identifiers.py`: RFC pattern and mod 11 with the source cited; CURP pattern only.
- [x] 2.6 REFACTOR; GATE; SHIP `feat(core): add money parsing and identifier validation`.

### S3a: Entities, findings, first rules (~330) | needs S2 | parallel with S5a | feat/s3a-entities-evidence

`RawExtraction` and `ExtractionMeta` are declared here, not with the ports, so that S4b can depend on S3a only.

- [x] 3a.1 RED `tests/unit/core/test_review.py`: `DocumentText` rejects empty text and exposes sha256; status and `in_review` derive from findings; a voiding finding covers every field; every finding names its rule (RV "Review outcome").
- [x] 3a.2 GREEN `app/core/document.py`, `app/core/receipt.py` (`ExtractedField`, `PayrollLine`, `Receipt`, `RawExtraction`, `ExtractionMeta`, `ReferenceReceipt`, `ReferenceUnreadable`, `REQUIRED_FIELDS`), `app/core/review.py`.
- [x] 3a.3 RED `tests/unit/core/validation/test_evidence_rule.py`: RV "Evidence check" (Evidence found, Evidence missing or not in the text), value outside the fragment, NFC and whitespace; RE "Fixed extraction schema" (Missing required field, No other payments).
- [x] 3a.4 GREEN `app/core/validation/rule.py` (`ValidationRule`, `RuleContext`), `app/core/validation/evidence_rule.py`.
- [x] 3a.5 RED `tests/unit/core/validation/test_identifier_rules.py`: RV "RFC validation" (Wrong check digit), RV "CURP format validation" (Month outside the pattern): review, never rejection.
- [x] 3a.6 GREEN `app/core/validation/identifier_rules.py`.
- [x] 3a.7 REFACTOR; GATE; SHIP `feat(core): add receipt entities, findings and evidence rules`.

### S3b: Arithmetic, period, extraordinary (~220) | needs S3a | feat/s3b-arithmetic-rules

- [x] 3b.1 RED `tests/unit/core/validation/test_net_pay_rule.py`: RV "Net pay arithmetic" (Totals agree, One cent off); no income total; a printed but unparsed total is skipped.
- [x] 3b.2 GREEN `app/core/validation/net_pay_rule.py`.
- [x] 3b.3 RED `tests/unit/core/validation/test_line_totals_rule.py`: RV "Line sums match totals" (Deduction lines agree, Omitted loan line; its capacity half is in 4c.3).
- [x] 3b.4 GREEN `app/core/validation/line_totals_rule.py`.
- [x] 3b.5 RED `tests/unit/core/validation/test_period_rule.py`: RV "Coherent period" (Valid period, Reversed period); impossible calendar date.
- [x] 3b.6 GREEN `app/core/validation/period_rule.py`.
- [x] 3b.7 RED `tests/unit/core/validation/test_default_rules.py`: RV "Review outcome" (Clean ordinary receipt, Extraordinary receipt); spec tension: an absent total deductions counts as zero in the arithmetic and still goes to review as a missing required field.
- [x] 3b.8 GREEN `app/core/validation/extraordinary_rule.py`, `app/core/validation/__init__.py` (`default_rules()`).
- [x] 3b.9 Close the tension: add one sentence stating both behaviours to `openspec/changes/m1-extraction-validation/specs/receipt-validation/spec.md`.
- [x] 3b.10 REFACTOR; GATE; SHIP `feat(core): add arithmetic, period and extraordinary payroll rules`.

### S4a: Capacity and ports (~270) | needs S3a | parallel with S3b, S4b | feat/s4a-capacity-ports

- [x] 4a.1 RED `tests/unit/core/test_capacity.py`: DC "Existing loan classification" (Loan codes, Code 004 matches the list, Code 004 does not match); accents ignored; ABONO, AHORRO, CUOTA, SEGURO do not match.
- [x] 4a.2 RED same file: DC "Capacity formula" (Reference example, Zero floor, Rounded once, Exact half); DC "Withheld capacity" (Required field in review, Extraordinary receipt, Zero is not withheld).
- [x] 4a.3 GREEN `app/core/capacity.py` (`CapacityPolicy`, `discount_capacity`, calculated or withheld result), `app/settings.py`.
- [x] 4a.4 RED `tests/unit/core/test_ports.py`: failure values are immutable and carry no message text; `AuditEntry` holds ids, enums and counts only (RE "No personal data in logs").
- [x] 4a.5 GREEN `app/core/ports.py` (`DocumentReader`, `FieldExtractor`, `AuditLog`, `ReadFailure`, `ExtractionRejected`, `AuditEntry`).
- [x] 4a.6 REFACTOR; GATE; SHIP `feat(core): add discount capacity and ports`.

### S4b: Normalization (~200) | needs S3a | feat/s4b-normalization

- [x] 4b.1 RED `tests/unit/core/test_normalization.py`: RE "Values as printed, with evidence" (Amount as printed); unparseable text gives no value plus a finding (RV "Amounts in integer cents": Ambiguous amount); dates; empty line parts are missing; "Extraordinaria" never reads as ordinary.
- [x] 4b.2 GREEN `app/core/normalization.py`.
- [x] 4b.3 REFACTOR; GATE; SHIP `feat(core): normalize printed values`.

### S4c: Use case (~290) | needs S3b, S4a, S4b | feat/s4c-use-case

- [x] 4c.1 Create `tests/fakes.py`: reader, audit log, and an extractor that fails the test if called after a `ReadFailure`.
- [x] 4c.2 RED `tests/unit/core/test_analyze_receipt.py`: DR "Documents that cannot be read" (No text layer, Damaged file: extractor not called); RE "Values as printed, with evidence" (Response outside the schema); RV "XML comparison" (unreadable XML goes to review).
- [x] 4c.3 RED same file: clean receipt accepted with capacity; RV "Line sums match totals" (Omitted loan line: capacity withheld); RE "Fixed extraction schema" (Missing required field).
- [x] 4c.4 RED `tests/unit/test_log_redaction.py`: RE "No personal data in logs" (Processing fails): canary name, RFC, CURP, amount and source text are absent.
- [x] 4c.5 GREEN `app/core/analyze_receipt.py`, `app/infrastructure/__init__.py`, `app/infrastructure/in_memory_audit_log.py`.
- [x] 4c.6 REFACTOR; GATE; SHIP `feat(core): add receipt analysis use case`.

## Phase 3: Synthetic corpus

### S5a: Identities, records, XML writer (~310) | needs S2 | parallel with the domain chain | feat/s5a-corpus-xml

- [x] 5a.1 Open item: confirm the SAT c_TipoOtroPago codes for travel expenses and tax refunds (not the employment subsidy).
- [x] 5a.2 RED `tests/unit/corpus/test_identities.py`: SC "Identities that belong to nobody" (Generated employee, Generated RFC check digit); 12-character employer RFC with an impossible date.
- [x] 5a.3 GREEN `eval/__init__.py`, `eval/corpus/__init__.py`, `eval/corpus/identities.py`; add eval to the mypy scope in `pyproject.toml`.
- [x] 5a.4 RED `tests/unit/corpus/test_cfdi_writer.py`: SC "XML ground truth" (name, RFC, employer and total in the CFDI, the rest in nomina12); marked synthetic, unsigned; same seed, same XML.
- [x] 5a.5 GREEN `eval/corpus/records.py` (plain CFDI values, so no dependency on S3a; cite the catalog), `eval/corpus/cfdi_writer.py`.
- [x] 5a.6 REFACTOR; GATE; SHIP `feat(corpus): generate synthetic identities and CFDI XML`.

### S5b: XML reader and comparison (~240) | needs S3b, S5a | feat/s5b-xml-reader

- [x] 5b.1 RED `tests/integration/test_cfdi_round_trip.py`: SC "XML ground truth" (Values survive a round trip); malformed XML and entity expansion give `ReferenceUnreadable`.
- [x] 5b.2 GREEN `app/infrastructure/cfdi_xml_reader.py`; add defusedxml in `pyproject.toml` and `uv.lock`.
- [x] 5b.3 RED `tests/unit/core/validation/test_reference_rule.py`: RV "XML comparison" (Net pay differs, No XML).
- [x] 5b.4 GREEN `app/core/validation/reference_rule.py`; register it in `app/core/validation/__init__.py`.
- [x] 5b.5 REFACTOR; GATE; SHIP `feat(xml): read the CFDI reference and compare fields`.

### S6a: Layout A and PDF reader (~230) | needs S4a, S5a | feat/s6a-pdf-layout

- [x] 6a.1 RED `tests/contract/test_document_reader_contract.py`: DR "Documents that cannot be read" (No text layer, Damaged file); text is never empty.
- [x] 6a.2 RED `tests/integration/test_pdf_text.py`: DR "Digital PDF text" (Digital receipt, Several pages); SC "Digital PDF layout" (Printed values match).
- [x] 6a.3 GREEN `eval/corpus/pdf_layouts.py` (layout A, invariant mode, reportlab in the eval group), `app/infrastructure/pdf_text_reader.py` (pypdfium2); make `.github/workflows/ci.yml` sync the eval group.
- [x] 6a.4 Open item: pin the text SHA-256 of one seeded receipt in `tests/integration/test_pdf_text.py`; it must pass on Windows and in Linux CI before anything is recorded.
- [x] 6a.5 REFACTOR; GATE; SHIP `feat(corpus): render layout A and read digital PDF text`.

### S6b: Cases, tampering, corpus command (~270) | needs S6a | feat/s6b-corpus-build

- [x] 6b.1 RED `tests/integration/test_corpus_build.py`: SC "Corpus size and coverage" (Complete corpus: 30 = 24 clean + 6 tampered, every listed case); every identifier has an impossible date; text hashes match the manifest.
- [x] 6b.2 RED same file: SC "Tampered receipts" (Altered net pay, plus the other five design kinds, each with fields, rule name and `supply_reference`); SC "Reproducible generation" (Same seed twice).
- [x] 6b.3 GREEN `eval/corpus/cases.py`, `eval/corpus/tamper.py`, `eval/corpus/build.py`.
- [x] 6b.4 RED `tests/unit/evaluation/test_cli_errors.py`: RE "No personal data in logs" (Processing fails): command errors show exception type and document id only.
- [x] 6b.5 GREEN `eval/__main__.py` (corpus command, one top-level error handler).
- [x] 6b.6 Run `uv run python -m eval corpus`; commit `data/synthetic/manifest.json`; ignore the generated PDF and XML files in `.gitignore`.
- [x] 6b.7 REFACTOR; GATE; SHIP `feat(corpus): build the corpus with mandatory and tampered cases`.

## Phase 4: Extraction and evaluation

### S7a: Schema, prompt, record/replay, no AWS (~300) | needs S4c | feat/s7a-schema-replay

- [x] 7a.1 RED `tests/unit/infrastructure/test_extraction_schema.py`: RE "Fixed extraction schema" (exact fields, 11 unions, 0 optional, no additional properties); document text sits inside document tags.
- [x] 7a.2 RED same file: RE "Values as printed, with evidence" (Amount as printed; Response outside the schema: malformed or extra field is rejected without message text).
- [x] 7a.3 GREEN `app/infrastructure/extraction_schema.py` (Pydantic models, JSON schema, prompt, `PROMPT_VERSION`, `prompt_sha256`); add pydantic.
- [x] 7a.4 RED `tests/unit/infrastructure/test_replay_extractor.py`: RE "Recording validity" (Prompt changed: fails, never a real call); keyed by text hash, prompt version and profile id; keeps response, tokens, latency and date; a rejection round-trips.
- [x] 7a.5 GREEN `app/infrastructure/replay_extractor.py` (store, recording decorator, replay).
- [x] 7a.6 RED then GREEN `tests/contract/test_field_extractor_contract.py` (fake, replay): RE "Interchangeable model providers" (Replay without credentials); evidence per value, string amounts, full meta, no values on rejection.
- [x] 7a.7 REFACTOR; GATE; SHIP `feat(extraction): add schema, prompt and record/replay`.

### S7b: Bedrock adapter, guard, recorded run (~290) | needs S6b, S7a | feat/s7b-bedrock

Every real call needs the user's explicit approval in the session, an existing AWS budget alert, and total milestone spend within USD 5. At the design's prices, 30 calls of up to 16,000 output tokens cost under USD 0.30.

**Real AWS**

- [ ] 7b.1 SUPERSEDED BY 7d.9 (2026-12-29: Bedrock quota denied by AWS; not to be run). BLOCKED ON USER APPROVAL: validate the request shape with one real call (throwaway script outside the repository, synthetic document): schema in outputConfig.textFormat, blocks selected by type, maxTokens, timeout of at least 120 s, usage and latency fields.
  - First (user): approve in this session, name the budget alert, and grant bedrock:InvokeModel on the profile and destination-region models, with the ARN form confirmed in AWS documentation (open item). Worst case is under USD 0.01 with maxTokens up to 16,000. It may run as soon as S7a is merged.
- [ ] 7b.2 (moved to 7d.10 on 2026-12-29, for the Anthropic API; the IAM item stays on hold) Settle maxTokens and the input-estimate margin (open items) in `app/settings.py`; close the request-shape and IAM items in `openspec/changes/m1-extraction-validation/design.md`.

**No AWS account needed**

- [x] 7b.3 RED `tests/unit/infrastructure/test_spend_guard.py`: RE "Spending guard" (Run not approved; Limit would be exceeded: recordings kept); unpriced profile refused; each call rounded up.
- [x] 7b.4 GREEN `app/infrastructure/spend_guard.py`, price table and USD 5 budget in `app/settings.py`; the first ledger entry is the 7b.1 call.
- [x] 7b.5 RED `tests/unit/infrastructure/test_bedrock_extractor.py` (stub client): validated shape, no sampling parameters or forced tool choice, truncated or textless response is incomplete, usage and latency reach meta. Add the live-marked fixture to `tests/contract/test_field_extractor_contract.py`.
- [x] 7b.6 GREEN `app/infrastructure/bedrock_extractor.py` (guard required, client injected); boto3 in a live group in `pyproject.toml`, absent from CI.
- [x] 7b.7 RED `tests/unit/evaluation/test_record_command.py`: a missing `--live`, NOMINA_ALLOW_SPEND=1 or `--budget-alert` stops before any call (RE "Spending guard": Run not approved); other commands work without boto3.
- [x] 7b.8 GREEN `eval/wiring.py`, `eval/__main__.py` (record command; boto3 imported only on that path).
- [x] 7b.9 Freeze the corpus: extend `tests/integration/test_corpus_build.py` so every printed amount, date and payroll type normalizes to the manifest value; prompt and schema final. Later changes need a new approved run.

**Real AWS**

- [ ] 7b.10 SUPERSEDED BY 7d.11 (2026-12-29: Bedrock quota denied by AWS; not to be run). BLOCKED ON USER APPROVAL: run `uv run --isolated --locked --group live python -m eval record --live --provider bedrock --budget-alert <name>`; commit `data/synthetic/recordings/extraction.jsonl` and `data/synthetic/recordings/spend-ledger.json`.
  - Corrected on 2026-12-29: the earlier command lacked `--group live`, so it ended in `ModuleNotFoundError`.

**No AWS account needed**

- [x] 7b.11 After 7d.11: replay the whole corpus with no provider credentials (RE "Interchangeable model providers": Replay without credentials).
- [ ] 7b.12 REFACTOR; GATE; SHIP `feat(extraction): add guarded Bedrock adapter and recordings`.

### S7d: Anthropic API adapter (fallback provider) | needs S7b without its real calls | feat/s7d-anthropic-extractor

AWS denied the Bedrock quota (applied quota 0, increase request refused on 2026-12-29). The user approved the fallback of `AGENTS.md` that day: real calls go to the Anthropic API behind the same port (design D15). The Bedrock adapter stays, tested with a stub client. Budget: 400 changed lines of production code.

**No account needed**

- [x] 7d.1 Update the `receipt-extraction` spec ("Interchangeable model providers", "Spending guard"), `design.md` (D15, "Provider swap") and this file; record the swap in `AGENTS.md`.
- [x] 7d.2 RED `tests/unit/infrastructure/test_spend_guard.py`: price of `claude-haiku-5-5`. RED `tests/unit/infrastructure/test_anthropic_extractor.py` (stub client): documented request and nothing else; last text block read, thinking ignored; tokens and measured latency reach meta and the ledger; RE "Interchangeable model providers" (Response that did not end normally); worst case reserved before the call; RE "Spending guard" (Limit would be exceeded; Model without a price).
- [x] 7d.3 GREEN `app/infrastructure/anthropic_extractor.py` (guard required, client injected, no SDK import); provider, model id and price in `app/settings.py`.
- [x] 7d.4 RED then GREEN `tests/contract/test_field_extractor_contract.py`: Anthropic entry with a stub client (RE "Interchangeable model providers": Same response from another provider); live entries `live-anthropic` and `live-bedrock`, deselected by default.
- [x] 7d.5 RED `tests/unit/evaluation/test_record_command.py`: RE "Spending guard" (Run not approved, with both providers; Bedrock run without a budget alert; Approved Anthropic run without a budget alert); RE "Interchangeable model providers" (Provider not named); one attempt and a long timeout, no key passed; other commands work without the SDK.
- [x] 7d.6 GREEN `eval/wiring.py`, `eval/record.py`, `eval/__main__.py` (`--provider`; `anthropic` imported only on the live path).
- [x] 7d.7 Add `anthropic` to the `live` group in `pyproject.toml` and regenerate `uv.lock`; it stays out of the default groups and of CI.
- [x] 7d.8 REFACTOR; GATE; push `feat/s7d-anthropic-extractor`.

**Real Anthropic API**

Every real call needs the user's explicit approval in the session, prepaid credit in the account, and total milestone spend within USD 5. Both commands need `NOMINA_ALLOW_SPEND=1` and credentials that the SDK finds in the environment.

- [x] 7d.9 BLOCKED ON USER APPROVAL: validate the request shape with one real call, counted in the ledger: `uv run --isolated --locked --group live pytest tests/contract -m live -k "every_value and live-anthropic" --no-cov`. Without `every_value`, the selection makes two calls.
- [x] 7d.10 Settle maxTokens and the input-estimate margin in `app/settings.py` from that call; close the request-shape item in `design.md`. Settled 2026-12-30: both values kept (31 completed calls: at most 2,694 input tokens against an estimate near 6,600, at most 1,535 output tokens against 16,000).
- [x] 7d.11 BLOCKED ON USER APPROVAL: run `uv run --isolated --locked --group live python -m eval record --live --provider anthropic`; commit `data/synthetic/recordings/extraction.jsonl` and `data/synthetic/recordings/spend-ledger.json`.

### S8a: Metrics and runner (~310) | needs S5b, S7d | feat/s8a-metrics

- [ ] 8a.1 RED `tests/unit/evaluation/test_metrics.py`: EV "Extraction metrics" (Errors in and out of review); missing or invented values are wrong; lines match on kind, code, concept and cents; receipts sent to review.
- [ ] 8a.2 RED same file: EV "Tampered receipt results" (One tampered receipt missed); EV "Cost and latency per document" (Cost from recorded tokens), rejected calls counted, p50 and p95.
- [ ] 8a.3 RED `tests/unit/evaluation/test_runner.py`: EV "Fair scoring" (XML withheld from the pipeline); XML supplied only when the label sets `supply_reference`.
- [ ] 8a.4 GREEN `eval/metrics.py`, `eval/runner.py`.
- [ ] 8a.5 REFACTOR; GATE; SHIP `feat(eval): compute extraction metrics`.

### S8b: Results table and README (~270) | needs S8a | feat/s8b-results-table

- [ ] 8b.1 RED `tests/unit/evaluation/test_table.py`: EV "One command regenerates the table" (Repeated run, Missing recording); fake recordings refused; unused recording fails the check; latency labelled as model call time.
- [ ] 8b.2 RED same file: EV "Stated limits" (Release without S9); DP "Single credential-free workflow" (Results table is stale).
- [ ] 8b.3 GREEN `eval/table.py`, `eval/__main__.py` (run, run --check).
- [ ] 8b.4 Write `README.md` in Spanish: results markers, stated limits, the provider that was measured and why it is not Bedrock (design D15), why validators accept impossible dates (SC "Identities that belong to nobody"), out-of-scope items as next steps; then run `uv run python -m eval run`.
- [ ] 8b.5 Add corpus generation and run --check to the quality job in `.github/workflows/ci.yml`.
- [ ] 8b.6 REFACTOR; GATE; SHIP `feat(eval): publish the results table and README`.

### Release v0.1.0 (not a slice) | needs S8b

- [ ] R.1 Verify the proposal's success criteria: CI green without AWS credentials, one command regenerates the table, every accepted field has evidence, 30 to 50 receipts, ledger within USD 5.
- [ ] R.2 Cut release/0.1.0 from develop and open a PR into main; the user merges with a merge commit (DP "Gitflow branches": Release targets main).
- [ ] R.3 Tag v0.1.0 on that commit of main (DP "Commit messages and release tag": Milestone 1 release); return the release to develop through a merge-commit PR.

---

**CUT LINE: everything above is the presentable Milestone 1 (digital PDFs only). S9a and S9b are dropped first.**

---

## Phase 5: Layouts and scans

### S9a: Layouts B and C (~230) | needs S8b | feat/s9a-layouts

- [ ] 9a.1 RED `tests/integration/test_pdf_text.py`: SC "Digital PDF layout" (Printed values match) for layouts B and C.
- [ ] 9a.2 RED `tests/integration/test_corpus_build.py`: SC "Additional layouts": each receipt records its layout, and text hashes stay unchanged.
- [ ] 9a.3 GREEN `eval/corpus/pdf_layouts.py`, `eval/corpus/cases.py`, regenerated `data/synthetic/manifest.json`; no receipt changes layout yet, so recordings stay valid.
- [ ] 9a.4 GATE; `uv run python -m eval run --check`; SHIP `feat(corpus): add layouts B and C`.

### S9b: Scans, OCR, results by type (~360) | needs S9a | feat/s9b-scans

- [ ] 9b.1 Open item: check RapidOCR wheels for Python 3.12 and its accuracy on a synthetic Spanish scan; stop and report if unusable.
- [ ] 9b.2 RED `tests/contract/test_document_reader_contract.py` (ocr marker, no rapidocr import at collection): DR "Local OCR for scans" (Skewed scan, Digital PDF does not use OCR, Blank scan); SC "Skewed scans" (Scan has no text layer).
- [ ] 9b.3 GREEN `eval/corpus/scan.py`, `app/infrastructure/ocr_reader.py`; ocr group in `pyproject.toml`.
- [ ] 9b.4 RED `tests/integration/test_corpus_build.py`, `tests/unit/evaluation/test_table.py`: SC "Additional layouts" (Layout variety), document_type labels; EV "Results by document type" (Scans evaluated).
- [ ] 9b.5 GREEN `eval/metrics.py`, `eval/table.py`, `eval/corpus/cases.py`: 50 receipts, 10 of them scans, three layouts; commit scan images and OCR text so CI needs no OCR.
- [ ] 9b.6 BLOCKED ON USER APPROVAL: freeze the corpus, run the second recording, update recordings, ledger and README table.
- [ ] 9b.7 GATE; SHIP `feat(ocr): read skewed scans and report by document type`. Past 400 lines, move the results by document type to their own PR.

## Schedule to 2026-12-27

| Date | Slices (PRs) | Needs the user |
|---|---|---|
| Tue 12-22 | S0, S1 (1) | GitHub settings; start AWS prerequisites |
| Wed 12-23 | S2, S3a, S3b, S5a (4) | Review and merge 4 |
| Thu 12-24 | S4a, S4b, S4c (3) | Review 3 |
| Fri 12-25 | S6a, S7a (2), task 7b.1 | Review 2; approve the request-shape call |
| Sat 12-26 | S6b, S7b, S5b (3) | Approve the recorded run; review 3 |
| Sun 12-27 | S8a, S8b (2), release | Review 2; merge the release |

**Do 15 PRs fit?** Not safely. The plan reaches the cut line only with no slack: every PR merged the day it opens (up to 15 hours of review at the 60-minute ceiling per PR), work on 12-24 and 12-25, no rework, and AWS access working at the first call.

**What slips**: S8a, S8b and the release, to 12-28. S5b is not needed for the paid run, so it can fill any wait.

**Recommended cut**: take S9a and S9b off the plan for the 2027-01-02 presentation date. Keep every test, the XML comparison and the stated limits. Take a late Milestone 1 tail out of Milestone 2's time.

**Checkpoints**: by the end of 12-23, five PRs merged (S1, S2, S3a, S3b, S5a); otherwise announce 12-28 then. If access or approval is still missing at the end of 12-26, decide on the fallback provider from `AGENTS.md`; that work is not counted here.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | ~4,150 to the cut line (15 PRs); ~4,740 with S9 (17 PRs). Tests included; estimates, not measurements |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | One PR per slice into develop, in dependency order |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

**Chain decision: needed, but narrow.** Gitflow and the proposal already fix one `feat/*` PR per slice into `develop`. Recommendation: stacked PRs with `develop` as the trunk (the `stacked-to-main` option), where a dependent slice may start on its unmerged parent branch and is rebased after the parent's squash. A feature-branch chain would add a tracker on top of `develop` with no benefit, and no slice forecasts a `size:exception`. Also needed before apply: the user's go-ahead for commits and pushes, and who opens PRs.

### Suggested Work Units

One PR per unit. Focused tests run as `uv run pytest <paths> --no-cov`; the coverage gate applies to the full run. Per-slice risk: High from 350 lines, Medium from 300, else Low. The design has already raised three forecasts by 90 to 130 lines, so watch the Medium slices.

| Unit | Lines, risk | Focused test paths | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| S1 toolchain, CI | ~300, Medium | `tests/test_smoke.py tests/architecture tests/unit/tools` | CI run on the PR | toolchain files, CI, `tools/` |
| S2 money, identifiers | ~320, Medium | `tests/unit/core/test_money.py tests/unit/core/test_identifiers.py` | N/A: pure functions | two core modules |
| S3a entities, evidence | ~330, Medium | `tests/unit/core/test_review.py tests/unit/core/validation` | N/A: pure rules | entities and first rules |
| S3b arithmetic rules | ~220, Low | `tests/unit/core/validation` | N/A: pure rules | four rule modules |
| S4a capacity, ports | ~270, Low | `tests/unit/core/test_capacity.py tests/unit/core/test_ports.py` | N/A: no driver yet | capacity, ports, settings |
| S4b normalization | ~200, Low | `tests/unit/core/test_normalization.py` | N/A: pure function | `normalization.py` |
| S4c use case | ~290, Low | `tests/unit/core/test_analyze_receipt.py tests/unit/test_log_redaction.py` | N/A: fakes only | use case, audit log, fakes |
| S5a identities, XML | ~310, Medium | `tests/unit/corpus` | N/A: no command yet | `eval/corpus/` |
| S5b XML comparison | ~240, Low | `tests/integration/test_cfdi_round_trip.py tests/unit/core/validation/test_reference_rule.py` | Round trip in a temp directory | XML reader, reference rule |
| S6a PDF render, read | ~230, Low | `tests/contract/test_document_reader_contract.py tests/integration/test_pdf_text.py` | Render and read one receipt | layout, PDF reader |
| S6b corpus | ~270, Low | `tests/integration/test_corpus_build.py tests/unit/evaluation/test_cli_errors.py` | `eval corpus` twice, same hashes | build modules, manifest |
| S7a schema, replay | ~300, Medium | `tests/unit/infrastructure tests/contract` | Replay a fixture without credentials | schema, replay |
| S7b Bedrock, recordings | ~290, Low | `tests/unit/infrastructure/test_spend_guard.py tests/unit/infrastructure/test_bedrock_extractor.py` | Unapproved run stops; approved `eval record` | adapter, guard, recordings; keep the ledger |
| S7d Anthropic API | ~150, production code only | `tests/unit/infrastructure/test_anthropic_extractor.py tests/unit/evaluation tests/contract` | Unapproved run stops with both providers; approved `eval record` | adapter, provider selection, `anthropic` in the `live` group |
| S8a metrics | ~310, Medium | `tests/unit/evaluation` | N/A: command arrives in S8b | metrics, runner |
| S8b table, README | ~270, Low | `tests/unit/evaluation/test_table.py` | `eval run`, then `eval run --check` | table, README, CI step |
| S9a layouts | ~230, Low | `tests/integration` | `eval run --check` | layouts B and C |
| S9b scans, OCR | ~360, High | `tests/unit/evaluation`; then `tests/contract -m ocr` | `eval run` with scans | OCR, scans, second recording |
