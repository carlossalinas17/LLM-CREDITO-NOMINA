# Design: Extraction, Validation and Metrics (Milestone 1)

The LLM returns verbatim strings with evidence; the domain parses, validates and computes. Three one-method ports, a list of single-purpose rules, one pure capacity function, and an evaluation that replays committed recordings so CI needs no AWS.

**Review first**: Decisions D1 to D6 and D14, then the slice table in Rollout.
**Not designed here**: RAG ports, API, Textract, DynamoDB, deployment (M2, M3).
**Precedence**: the seven specs win wherever this design differs from them.
**Verified, not run**: the Bedrock details were checked on 2026-12-22 against AWS and Anthropic documentation and handed to this phase. No request has been sent; the first real call in S7b validates the request shape.
**Changed on 2026-12-29**: AWS denied the Bedrock quota, so real calls go to the Anthropic API (D15). The Bedrock details below still describe the adapter that stays in the repository.

## Technical Approach

Hexagonal. `app/core` uses the standard library only (dataclasses, `decimal`, `Protocol`). Adapters live in `app/infrastructure`. The only driver in M1 is the `eval` CLI, which is also the composition root.

## Architecture Decisions

| # | Decision | Choice | Rejected | Rationale |
|---|---|---|---|---|
| D1 | LLM output | Verbatim text plus evidence fragment per field; amounts and dates stay strings | Typed numbers from the LLM | The LLM does no math or reformatting; parsing is deterministic code; evidence check becomes a substring test |
| D2 | Review status | Derived from findings (`Finding(field, reason, rule)`), not stored on the field | Status flag on each field | One source of truth; rules stay independent |
| D3 | Rules | `ValidationRule` Protocol; the use case receives `Sequence[ValidationRule]`; all rules always run | Chain with early exit; base class | Open/closed; the analyst sees every reason |
| D4 | XML reference | Driver parses XML to `ReferenceReceipt` or `ReferenceUnreadable` and passes it to the use case | A fourth port | Input data, not a service; one implementation |
| D5 | Capacity | Pure function `discount_capacity(receipt, outcome, policy)` returning `CapacityCalculated \| CapacityWithheld` | `Money \| None`; service class | The withheld reasons must be visible; no state to hold |
| D6 | Recording level | Record the port output (`RawExtraction` or `ExtractionRejected`, as JSON), via a decorator | Record raw Bedrock responses | A fallback provider gets record/replay unchanged; a malformed response is recorded with its cost and replays as the same review |
| D7 | Recording key | `sha256(document text)` + prompt version + inference profile id | Hash of PDF bytes | The text is what the model sees; PDF bytes may vary |
| D8 | LLM schema | Pydantic models in infrastructure only (`extra="forbid"`); the JSON schema generated from them is sent as native structured output | Hand-written dict schema; forced tool choice | Schema and parser cannot drift; structured output accepts `$defs` and `$ref`; forced tool choice returns HTTP 400 on Sonnet 5.6 |
| D9 | Spend control | Bedrock adapter cannot be built without a `SpendGuard`; a live run needs `--live`, `NOMINA_ALLOW_SPEND=1` and `--budget-alert <name>`, all checked before the first call; `boto3` in an optional group absent from CI | Single flag; querying AWS Budgets | A copied command alone cannot spend; the spec asks for a confirmation at start, not a new AWS permission |
| D10 | Evaluation mode | Untampered receipts run without the XML, which only scores them. A tampered receipt gets the XML only when its label sets `supply_reference` | XML for every receipt; XML for none | With XML every extraction error is caught trivially; without it a PDF amount that differs from the XML is undetectable |
| D11 | Core boundary | `ast`-based test: `app/core` imports only stdlib and `app.core` | import-linter | No extra dependency |
| D12 | XML parsing | `defusedxml` from S5 | `xml.etree` | Uploads become untrusted in M3 |
| D13 | Config | Frozen dataclasses in `app/settings.py`, constructor injection | pydantic-settings, env files | Nothing is deployed in M1 |
| D14 | Port failures | Typed result values: `ReadFailure`, `ExtractionRejected`, `ReferenceUnreadable` | Exceptions; `None` | mypy forces every caller to handle them; a rejection can be recorded; a code carries no message text that could leak |
| D15 | Provider of the real calls (2026-12-29) | Anthropic API through the official SDK, by default; Bedrock stays selectable with `--provider bedrock`. See "Provider swap" | Waiting for the Bedrock quota; deleting the Bedrock adapter | AWS denied the quota (applied quota 0, increase refused). This is the fallback of `AGENTS.md`; the port, the prompt and the schema do not change |

### Domain model (`app/core`)

| Type | Shape | Note |
|---|---|---|
| `Money` | `cents: int`; `from_text` parses exactly through `Decimal` and never rounds; `times_basis_points` rounds half away from zero in integer arithmetic | The capacity computation is the only rounding; no floats |
| `DocumentText` | `text: str` (never empty), `sha256: str` | `app/core/document.py`, from S3a |
| `ExtractedField[T]` | `name`, `raw: str \| None`, `value: T \| None`, `evidence: str \| None` | `raw` feeds the evidence rule |
| `PayrollLine` | `kind` (earning, deduction, other payment), `sat_code` (deduction lines only), `concept`, `amount`, `evidence` | `kind` is the list the line arrived in; the LLM classifies nothing |
| `Receipt` | employee name, RFC, CURP, employer name, period start, period end, payroll type, total earnings, total deductions, net pay, total other payments, `lines` | Exactly the `receipt-extraction` schema; `REQUIRED_FIELDS` sits beside it |
| `ReferenceReceipt` | Same values, typed, no evidence. `ReferenceUnreadable` stands in for an XML that could not be parsed | XML ground truth |
| `Finding` | `field` (`None` means the whole receipt), `reason`, `rule` | Every review names its rule |
| `ReviewOutcome` | `status` (accepted, needs review), `findings`, `in_review(field)` | Derived from findings only (D2) |
| `CapacityResult` | `CapacityCalculated(amount, loans, cap_basis_points)` or `CapacityWithheld(reasons, fields)` | Reasons: required field in review, extraordinary payroll. Never an amount |

**Amount grammar** (`Money.from_text`): optional `$`, digits with optional comma groups of exactly three, optional point with one or two decimals. Anything else (`10.000,00`, three decimals, a sign) returns no value and the field goes to review.

### Validation rules (`app/core/validation/`)

| Rule | Reasons emitted | Detail |
|---|---|---|
| `EvidenceRule` | missing value, missing evidence, evidence not in source, value not in evidence | Both sides NFC-normalized, whitespace collapsed, case kept. `missing value` applies to `REQUIRED_FIELDS` only: absent other payments are exempt |
| `RfcRule` | RFC format, RFC check digit | SAT pattern, impossible dates accepted; mod 11; failure means review, never rejection |
| `CurpRule` | CURP format | Pattern only, impossible dates accepted; no check digit |
| `NetPayRule` | net pay mismatch, no income total | Sole owner of `earnings + other payments - deductions = net`, integer cents, no tolerance. An absent total counts as zero; total earnings or total other payments must be present. Either failure flags every amount involved |
| `LineTotalsRule` | line totals mismatch | Spec requirement. Earning, deduction and other payment lines each add up to their total; a mismatch flags that total and its lines |
| `PeriodRule` | period incoherent | Both are real calendar dates and `start <= end`; otherwise both dates go to review. No limit on the span |
| `ExtraordinaryPayrollRule` | extraordinary payroll | Receipt-level finding; the fields stay accepted |
| `ReferenceComparisonRule` | reference mismatch | Skipped when no reference; the extracted value is never overwritten |

Unparseable text yields `value=None` plus a finding from `normalization.py`. An arithmetic rule skips a total that was printed but did not parse: it is already in review, and it is not "absent".

**Receipt-level findings** (`field=None`):

| Reason | Source | Rule named | Effect |
|---|---|---|---|
| unreadable document, no readable text | `ReadFailure` from the reader | `document_reading` | The LLM is not called; voids every value |
| extraction rejected | `ExtractionRejected` (malformed, extra field, incomplete) | `extraction_contract` | No value is accepted; voids every value |
| reference unreadable | `ReferenceUnreadable` | `reference_reading` | Receipt goes to review; comparison skipped; fields keep their own status |
| extraordinary payroll | `ExtraordinaryPayrollRule` | its own name | Receipt goes to review; capacity withheld |

A voiding finding makes `in_review(field)` true for every field, so capacity is withheld through the existing "required field in review" reason.

### Capacity policy

`max(0, round(cap x (net + loans)) - loans)`, one rounding, half away from zero, in `Money.times_basis_points`. `CapacityPolicy` holds `cap_basis_points=4000`, `loan_codes={009, 010, 011}`, `keyword_code=004` and the keyword list.

- **Keyword match**: concept uppercased, accents stripped, punctuation to spaces, tokenized. A 004 line is a loan when a token starts with `PRESTAM`, `CREDIT`, `FINANCIAM`, `AMORTIZ`, `ADEUD`, `MUTUO` or equals `PTMO`, `CRED`.
- **Deliberately excluded**: `ABONO`, `AHORRO`, `CUOTA`, `SEGURO` (ambiguous or not debt). No institution names.
- **Required fields** (`REQUIRED_FIELDS`, from the `receipt-extraction` table): employee name, RFC, CURP, employer name, period start, period end, payroll type, total earnings, total deductions, net pay, earning lines, deduction lines.
- **Optional**: total other payments and its lines. The lines become required once the total is present.

### Extraction (S7)

| Topic | Design |
|---|---|
| Call | Converse API on boto3 `bedrock-runtime`. Schema-conformant output through native structured output: `outputConfig.textFormat` with the JSON schema. No forced tool choice. No sampling parameters at all |
| Thinking | On by default: select response content blocks by type, set `maxTokens` to cover thinking plus output, read timeout of at least 120 seconds. A response cut by the token limit, or with no text block, is `ExtractionRejected(incomplete)` |
| Model | Claude Haiku 5.5 through the inference profile `global.anthropic.claude-haiku-5-5` (US regions require an inference profile). Profile id and region are configuration |
| Usage | Tokens from `usage.inputTokens` and `usage.outputTokens`; latency from `metrics.latencyMs` |
| Prompt | Transcriber role: copy values as printed, return the exact fragment as evidence, `null` when absent, never compute, sum, infer or reformat. Document text sits inside `<document>` tags and is declared data, not instructions |
| Schema | Eleven header fields, each a nullable object `{value, evidence}` holding plain strings. Three lists: `earning_lines[]` and `other_payment_lines[]` as `{concept, amount, evidence}`, `deduction_lines[]` as `{sat_code, concept, amount, evidence}`, plain strings, empty when nothing is printed. Every property required; `additionalProperties: false` on every object |
| Schema limits | Haiku 5.5 allows 16 union-typed and 12 optional properties. This schema has **11 unions** (the header field objects) and **0 optional**. Line components stay plain strings: one that is not printed comes back empty and normalization treats it as missing. A unit test counts both limits in the generated schema |
| Response check | The adapter parses the text block with the Pydantic models. Malformed JSON or an extra field such as `approved` becomes `ExtractionRejected(code, meta)`; the validation message is dropped. No retry |
| Version | `PROMPT_VERSION` constant plus `prompt_sha256` over prompt and schema |
| Recording | `data/synthetic/recordings/extraction.jsonl`, one sorted-key line per document: `document_sha256`, `prompt_version`, `prompt_sha256`, `model_id` (the profile id), `region`, `recorded_at`, `input_tokens`, `output_tokens`, `latency_ms`, `outcome` (`ok` or `rejected`), `extraction` (null when rejected), `rejection_code` (null when ok) |
| Staleness | Key miss or prompt hash mismatch raises `RecordingMissing` and exits non-zero; replay never falls through to a real call; unused recordings fail `--check` |
| Run start | A real run starts only with the approval (`--live`, `NOMINA_ALLOW_SPEND=1`) and the name of the existing AWS budget alert (`--budget-alert`), stored in the ledger. Either one missing stops the run before any model call |
| Guard | Budget USD 5 for the milestone (5,000,000 micro-USD); committed `spend-ledger.json`, each call rounded up; before every call it refuses when `spent + worst-case next call > budget`, or when the profile has no price entry. A stopped run keeps the recordings already made. The AWS budget alert stays the real backstop |
| Worst-case call | `bedrock-runtime` has no token-counting call for these models. Input is estimated locally and conservatively from the request size in bytes plus a fixed margin; output is `maxTokens` at the output price |
| Account | No use-case form for these models. The first call auto-subscribes and needs a payment method plus AWS Marketplace `Subscribe`, `Unsubscribe` and `ViewSubscriptions` permissions (user action) |
| IAM | `bedrock:InvokeModel` on the inference profile and on the model in each destination region. Exact ARN form: see Open Questions |

**Price table**, keyed by profile id, USD per million tokens (documentation, 2026-12-22):

| Profile | Input | Output |
|---|---|---|
| `global.anthropic.claude-haiku-5-5` (chosen) | 0.10 | 0.50 |
| `us.` profile for Haiku 5.5 (10% more) | 0.11 | 0.55 |
| `global.anthropic.claude-sonnet-5-6` | 2.00 | 10.00 |

The request carries no sampling parameters and no forced tool choice, so it is valid on both Haiku 5.5 and Sonnet 5.6.

### Provider swap (D15, S7d)

**Context**: AWS denied the Bedrock quota of the account on 2026-12-29. **Decision** (approved by the user that day): real calls go to the Anthropic API. **Consequences**: no AWS account is needed for Milestone 1, both adapters pass the same contract, and the README must name the provider that was measured (8b.4). The request shape comes from the documentation; the first real call (7d.9) validates it.

| Topic | Anthropic API |
|---|---|
| Call | `messages.create` of the `anthropic` SDK, in the `live` group. Schema in `output_config.format` (`json_schema`), effort `low` because this is transcription. No sampling parameters, tool choice, prefill or `thinking` setting |
| Client | Built only in `eval/wiring.py`, with no key in code: the SDK finds the credentials in the environment. 300 s timeout and no retries, so one reserved call is one request |
| Model | `claude-haiku-5-5`, the model planned for Bedrock. USD 0.10 and 0.50 per million tokens for prompts of up to 100,000 tokens; a receipt is far below that. A longer prompt has a higher price that the table does not hold |
| Response | JSON in the last `text` block, and only when `stop_reason` is `end_turn`. `max_tokens`, `refusal`, `schema_enforcement_failed` and any other give `ExtractionRejected(incomplete)`, with their cost |
| Usage | Tokens from `usage.input_tokens` and `usage.output_tokens`. The response has no latency field, so the adapter times the call: it includes the network, unlike `metrics.latencyMs` of Bedrock |
| Recording | Same file and key. The model id differs between providers, so their recordings never mix. The request names no region, so `region` is recorded as `workspace-default` |
| Run start | `--live` and `NOMINA_ALLOW_SPEND=1`. No budget alert: AWS does not bill these calls. The prepaid credit of the account is the external cap, and the ledger keeps an empty alert name |
| Guard | Unchanged: one ledger and one USD 5 budget for both providers |

### Synthetic corpus

| Topic | Design |
|---|---|
| Source of truth | One seeded `SyntheticReceipt` record renders both the XML and the PDF |
| Identities | Common given names, invented surnames and employers, impossible birth dates (30 February, 31 April), employee RFC with a computed valid check digit |
| Employer RFC | Twelve-character SAT pattern with an impossible date, like the employee identifiers |
| XML | CFDI 4.0 wrapper plus `nomina12`, unsigned and unstamped, marked synthetic |
| PDF | ReportLab, standard fonts, invariant mode. Prints every schema field, including payroll type and each line's concept and amount (plus SAT code on deductions). Layout A in S6a; B and C in S9a |
| Mandatory cases | At least one receipt each: other payments present; other payments absent; deduction code 009; 010; 011; code 004 with a keyword match; code 004 without one; extraordinary payroll. A test counts them in the manifest |
| Other payments | Travel expenses or tax refunds, per the SAT guide. Not the employment subsidy |
| Tampered cases | Net pay altered, RFC check digit broken, CURP malformed, period inverted, deduction line dropped, PDF amount differing from XML. Each label holds the fields expected in review, the rule expected to catch them, and `supply_reference` (true only for the XML mismatch) |
| Size | 30 at the cut line (24 clean, 6 tampered); 50 after S9, 10 of them skewed scans |
| Labels | S9a adds `layout` per receipt; S9b adds `document_type` (digital or scan) |
| Committed | Generator, seed, `manifest.json` (expected values, expected outcome and reasons, text hash), recordings, ledger. S9 also commits scan images and recorded OCR text |
| Generated, ignored | `data/synthetic/corpus/*.pdf`, `*.xml` |

**Ordering constraint**: the corpus freezes before the paid run. Any later corpus or prompt change needs a new approved run.

### Evaluation

Extraction metrics are computed **per field, over untampered receipts only**, and every ratio divides by all values of that field. Tampered receipts are scored separately.

| Metric | Definition |
|---|---|
| Accuracy | Values equal to the expected value, over all values |
| Sent to review | Values in review, over all values |
| **Wrong and not sent to review** | Wrong values not in review, over all values. Headline metric |
| Wrong value | Differs from the expected one, or is missing when one was expected, or was returned when none was expected |
| Value in review | A finding names the field or its line, or a voiding receipt-level finding exists |
| Normalization | Money by cents; dates by date; identifiers uppercased; names and concepts accent-folded with whitespace collapsed; each line is one value, matched as `(kind, sat_code, concept, cents)` |
| Receipts sent to review | Untampered receipts needing review, over untampered receipts |
| Tampered receipts | How many produced their expected review outcome (labelled fields and rule), as "N of M detected" |
| Cost per document | Recorded tokens times the price table, as exact integer arithmetic divided only for display; mean and total. Rejected responses count |
| Latency per document | Recorded model call time, labelled as such; p50 and p95. Reader time excluded |

`concept` is part of the line comparison because it drives the code 004 loan classification.

From S9b, every metric is reported separately for digital PDFs and for scans, using the `document_type` label.

The table is Markdown with Spanish labels, written between `<!-- results:start -->` and `<!-- results:end -->` in `README.md`. Its header line (corpus size, seed, model id, prompt version, recording date) comes from the recordings, so output is deterministic.

**README limits (S8b, in Spanish, next to the table)**:

| Statement | Source |
|---|---|
| Model, recording date, corpus size | Generated header line |
| The data is synthetic | Fixed text |
| Results apply only to the layouts tested | Fixed text |
| Only digital PDFs were measured | Generated while the manifest holds no scan, so it cannot be forgotten at the S8 cut line |
| Why validators accept impossible dates: the identities must belong to nobody | Fixed text |

| Command (planned, not yet run) | Effect |
|---|---|
| `uv run python -m eval corpus` | Generate the corpus |
| `uv run python -m eval run` | Replay, compute, rewrite the README section |
| `uv run python -m eval run --check` | Same, but fail when the README differs (CI) |
| `uv run --isolated --locked --group live python -m eval record --live --provider anthropic` | Guarded real calls; approval required |
| `uv run --isolated --locked --group live python -m eval record --live --provider bedrock --budget-alert <name>` | The same through Bedrock; approval and budget alert required |

### Toolchain and delivery

| Topic | Design |
|---|---|
| Project | `pyproject.toml`, uv, `requires-python = ">=3.12,<3.13"`, `uv.lock` |
| Dependencies | Runtime: `pypdfium2`, `defusedxml`, `pydantic`. Groups: `dev` (pytest, pytest-cov, ruff, mypy), `eval` (reportlab), `live` (anthropic, boto3), `ocr` (rapidocr, pillow) |
| Ruff | Lint (`E, F, I, B, UP, SIM, RUF`) and format, line length 100 |
| Mypy | `strict = true` on `app`, `eval`, `tests`; per-module `ignore_missing_imports` for untyped libraries |
| Pytest | Branch coverage, `--cov=app/core --cov-fail-under=90`; markers `live` and `ocr` deselected by default |
| CI | `.github/workflows/ci.yml` on PRs to and pushes on `develop` and `main`; `contents: read`; actions pinned by SHA; no secrets. Jobs: `branch-policy`, `quality` (format check, lint, mypy, pytest, and from S8 corpus plus `run --check`) |
| Main guard | `tools/branch_policy.py`: PRs to `main` only from `release/*` or `hotfix/*`. Head ref passed through `env`, never interpolated into the script |
| Gitflow | `feat/*`, `fix/*` squash into `develop`; `release/*`, `hotfix/*` merge-commit into `main`, tag, merge-commit back to `develop`. `release/0.1.0` gives `v0.1.0` |
| Rulesets | Required checks and PR-only branches need the repository public. Until then the guard runs but is not enforced |

### SOLID

| Principle | Where |
|---|---|
| Single responsibility | One class per rule; `Money` only arithmetic; reader, extractor, recording, guard are separate |
| Open/closed | New rule, layout, reader or provider is a new file plus one line of wiring |
| Liskov | One contract test per port runs against every implementation |
| Interface segregation | Three one-method ports; rules see only `RuleContext` |
| Dependency inversion | The use case depends on Protocols; wiring only in `eval/wiring.py` |

**Not built**: DI container, plugin registry, base-class hierarchies, repository layer, event bus, clock port, async, settings framework, result-monad library.

## Data Flow

    bytes --DocumentReader--> DocumentText --FieldExtractor--> RawExtraction
                                   |                                |
                                   |                     normalization (core)
                                   v                                v
                 RuleContext(receipt, text, reference?) --rules[]--> ReviewOutcome
                                                                     |
                              discount_capacity(receipt, outcome, policy) --> CapacityResult
                                                                     |
                                          AuditLog.record(ids, counts, reason codes)

    Failure branches (each ends in review, with capacity withheld where values are voided):
      DocumentReader   --> ReadFailure          : extractor not called
      FieldExtractor   --> ExtractionRejected   : no value accepted
      XML reader       --> ReferenceUnreadable  : rules run, comparison skipped

    Live:   RecordingExtractor(AnthropicExtractor(client, guard), store)   default
            RecordingExtractor(BedrockExtractor(client, guard), store)     --provider bedrock
    Replay: ReplayExtractor(store)

## File Changes

| File | Slice | Description |
|---|---|---|
| `.gitignore`, `AGENTS.md`, `CLAUDE.md`, `openspec/` | S0 | Bootstrap commit of the existing files on `main`; no PR |
| `pyproject.toml`, `uv.lock`, `.python-version`, `.gitignore` | S1 | Toolchain |
| `.github/workflows/ci.yml`, `tools/branch_policy.py` | S1 | CI and main guard |
| `tests/test_smoke.py`, `tests/architecture/test_core_imports.py`, `tests/unit/tools/test_branch_policy.py` | S1 | Smoke, boundary, guard |
| `AGENTS.md` | S1 | Modify: net pay wording corrected to earnings plus other payments minus deductions; Gitflow conventions; local readers in Milestone 1; API moved to Milestone 3 |
| `openspec/config.yaml` | S1 | Modify: test commands, once run |
| `app/core/money.py`, `app/core/identifiers.py` | S2 | Cents, exact parsing, RFC and CURP functions |
| `app/core/document.py`, `receipt.py`, `review.py`, `validation/rule.py`, `validation/evidence_rule.py`, `validation/identifier_rules.py` | S3a | `DocumentText`, entities, `REQUIRED_FIELDS`, findings, `RuleContext`, first rules |
| `app/core/validation/net_pay_rule.py`, `line_totals_rule.py`, `period_rule.py`, `extraordinary_rule.py`, `validation/__init__.py` | S3b | Remaining rules, `default_rules()` |
| `app/core/capacity.py`, `app/core/ports.py`, `app/settings.py` | S4a | Policy, loans, formula, ports and their result types |
| `app/core/normalization.py` | S4b | Printed strings to typed values, with findings |
| `app/core/analyze_receipt.py`, `app/infrastructure/in_memory_audit_log.py`, `tests/fakes.py` | S4c | Use case with fakes, failure branches, log redaction |
| `eval/corpus/identities.py`, `records.py`, `cfdi_writer.py` | S5a | Seeded records, employer RFC, XML |
| `app/infrastructure/cfdi_xml_reader.py`, `app/core/validation/reference_rule.py` | S5b | XML reader (returns `ReferenceUnreadable` on bad XML), comparison |
| `eval/corpus/pdf_layouts.py`, `app/infrastructure/pdf_text_reader.py` | S6a | Layout A; PDF reader with both read failures |
| `eval/corpus/cases.py`, `tamper.py`, `build.py`, `eval/__main__.py`, `data/synthetic/manifest.json` | S6b | Mandatory cases, tampered labels, corpus command, redacted CLI errors |
| `app/infrastructure/extraction_schema.py`, `replay_extractor.py`, `tests/contract/` | S7a | Prompt, schema, record/replay, contract |
| `app/infrastructure/bedrock_extractor.py`, `spend_guard.py`, `eval/wiring.py`, `data/synthetic/recordings/` | S7b | Live adapter, guard, recordings |
| `app/infrastructure/anthropic_extractor.py`, `eval/wiring.py`, `eval/__main__.py`, `app/settings.py` | S7d | Anthropic API adapter, provider selection |
| `eval/metrics.py`, `eval/runner.py` | S8a | Metrics and runner |
| `eval/table.py`, `eval/publish.py`, `README.md`, `ci.yml` | S8b | Table; replay, metrics and `--check`, refusing a recording with no settled call in the ledger (a fake response); README in Spanish with the stated limits |
| `eval/corpus/pdf_layouts.py`, `eval/corpus/cases.py` | S9a | Layouts B and C; `layout` label per receipt |
| `eval/corpus/scan.py`, `app/infrastructure/ocr_reader.py`, `eval/metrics.py`, `eval/table.py` | S9b | Scans, OCR, results by document type |

## Interfaces / Contracts

```python
class DocumentReader(Protocol):
    def read(self, content: bytes) -> DocumentText | ReadFailure: ...

class FieldExtractor(Protocol):
    def extract(self, document: DocumentText) -> RawExtraction | ExtractionRejected: ...

class AuditLog(Protocol):
    def record(self, entry: AuditEntry) -> None: ...          # ids, enums, counts only

class ValidationRule(Protocol):
    def check(self, ctx: RuleContext) -> Sequence[Finding]: ...

class AnalyzeReceipt:
    def __init__(self, reader, extractor, rules, policy, audit) -> None: ...
    def execute(self, content: bytes,
                reference: ReferenceReceipt | ReferenceUnreadable | None = None,
                ) -> ReceiptAnalysis: ...
```

| Result type | Fields | Returned when |
|---|---|---|
| `ReadFailure` | `code`: `unreadable_document` or `no_readable_text` | The file is not a valid PDF, or it yields no text. Never a successful empty reading |
| `ExtractionRejected` | `code`: `malformed`, `extra_field` or `incomplete`; `meta` | The response does not fit the schema. Carries no value and no message text |
| `ReferenceUnreadable` | none | The supplied XML cannot be parsed |

All three are frozen dataclasses in `app/core`, standard library only. `meta` on both extractor results carries `model_id`, `prompt_version`, token counts and `latency_ms`, so a rejected call still has its cost. `AuditEntry` has no free-text field, so no personal data can reach a log.

## Testing Strategy

| Layer | What | Approach |
|---|---|---|
| Unit, test first | Amount grammar (exact, never rounded), rounding ties in `times_basis_points`, RFC and CURP, each rule, capacity, normalization, use case | Table-driven from the spec scenarios; RFC vectors computed by hand, never by the function under test |
| Unit, test first | The three failure branches of the use case | The fake extractor fails the test if called after a `ReadFailure`; a rejected response accepts no value; an unreadable XML sends the receipt to review |
| Unit | Metrics, table, identities, guard, recording store | The spec's 10-receipt example (80%, 10%, 10%); "3 of 4 detected"; USD 0.0045 cost; temporary ledger |
| Unit | Schema and response check | Union count is 11 and optional count is 0; malformed JSON and an extra field both become `ExtractionRejected` |
| Unit | Guard and run start | No approval or no budget alert name stops before any call; the limit stops the run and keeps earlier recordings |
| Unit | Recording of a rejected response | Round trip; replay returns the same rejection without a call |
| Redaction | Logs and command-line errors carry document id, counts and exception type only | A canary name, RFC, CURP, amount and source text are fed in; they must be absent from `caplog` and from captured stderr |
| Redaction | Pydantic validation errors never reach logs or stderr | The adapter keeps only the rejection code and discards the exception; the CLI's single top-level handler prints the exception type and document id, never `str(exc)` |
| Contract | `FieldExtractor`: evidence for every non-null value, string amounts, complete meta on both result types, no values on a rejection | One suite; fixtures: fake, replay, Bedrock (`live`, skipped without opt-in) |
| Contract | `DocumentReader`: non-PDF bytes give `unreadable_document`; a page with no text gives `no_readable_text`; text is never empty | PDF reader; OCR (`ocr` marker) |
| Integration | XML write and read round trip; PDF text contains every printed value; manifest text hashes; manifest covers every mandatory case; every identifier carries an impossible date; `run --check` | Generated in a temporary directory |
| Architecture | Core import allowlist | `ast` walk |
| Smoke (S1) | `import app.core`, Python 3.12, boundary test | Proves runner, coverage and CI wiring |

## Threat Matrix

| Boundary | Applicability | Design response | Planned RED tests |
|---|---|---|---|
| Documentation-like paths | N/A: nothing classifies or executes files by path | | |
| Git repository selection | N/A: CI runs in the checkout root | | |
| Commit state | N/A: no workflow commits | | |
| Push state | N/A: no workflow pushes; the tag is manual | | |
| PR commands | Applicable: the main guard reads an attacker-controlled head ref | Ref passed as data through `env` to `branch_policy.is_allowed(base, head)`; deny by default; no `pull_request_target` | `release/0.1.0` to `main` allowed; `feat/x` to `main` denied; `xrelease/1` denied; `release/$(id)` handled as text; any head to `develop` allowed |

## Migration / Rollout

No migration. S0 is a direct bootstrap; every later slice is one PR into `develop`. Forecasts are changed lines including tests; they are estimates, not measurements.

**Budget**: 400 changed lines per PR. `uv.lock` and generated files such as `manifest.json`, the recordings and the ledger do not count.

| Slice | Scope | Forecast | Depends on |
|---|---|---|---|
| S0 | Bootstrap: first commit on `main`, create `develop`, rulesets | No PR | None |
| S1 | Toolchain, CI, main guard, `AGENTS.md` edit | ~300 | S0 |
| S2 | Money, identifiers | ~320 | S1 |
| S3a | `DocumentText`, entities, findings, evidence and identifier rules | ~330 | S2 |
| S3b | Net pay, line totals, period and extraordinary rules | ~220 | S3a |
| S4a | Capacity, ports, result types | ~270 | S3a |
| S4b | Normalization | ~200 | S3a |
| S4c | Use case, failure branches, fakes, log redaction | ~290 | S3b, S4a, S4b |
| S5a | Identities, employer RFC, records, XML writer | ~310 | S2 |
| S5b | XML reader, reference rule | ~240 | S3b, S5a |
| S6a | Layout A, PDF reader | ~230 | S4a, S5a |
| S6b | Mandatory cases, tampered labels, corpus command, manifest | ~270 | S6a |
| S7a | Prompt, schema, record/replay, contract; no AWS | ~300 | S4c |
| S7b | Bedrock adapter, guard, approved run. **First task: one real call that validates the request shape** | ~290 | S6b, S7a |
| S7d | Anthropic API adapter, provider selection, approved run (added on 2026-12-29) | ~150, production code only | S7b without its real calls |
| S8a | Metrics, runner | ~310 | S5b, S7d |
| S8b | Table, `--check`, README. **Cut line** | ~270 | S8a |
| S9a | Layouts B and C, `layout` label | ~230 | S8b |
| S9b | Scans, OCR, results by document type, corpus of 50, new approved run | ~360 | S9a |

**Re-forecast after the corrections**:

| Slice | Before | After | Reason | Action |
|---|---|---|---|---|
| S4b | ~370 | ~490 | Three failure branches, their tests and fakes, log redaction | Split into S4b (normalization) and S4c (use case) |
| S6 | ~370 | ~500 | Mandatory cases and their coverage test, both read failures, tampered labels, line printing | Split into S6a and S6b |
| S9 | ~500 | ~590 | Layout label, results by document type | Split into S9a and S9b |
| S4a, S5a, S7a, S7b, S8a, S8b | | +10 to +20 each | Result types, employer RFC, line lists, run start check, per-field metrics, README limits | None; all under 400 |

- **15 PRs reach the cut line**: the 13 of the corrected plan plus the two splits above.
- **Two chains after S2** can advance in parallel: domain (S3a to S4c) and corpus (S5a to S6b). They meet at S7b.
- S9a adds layout code and the `layout` label; no document text changes until S9b, so S9 needs a single approved run.
- S0 checks the repository's git identity before the first commit. The required CI check joins the rulesets once the S1 workflow exists.
- If S9b passes 400, the results by document type move to their own PR.

## Open Questions

- [x] **Anthropic request shape**: validated on 2026-12-30 by the first real call (7d.9) and the recorded run (7d.11): 31 completed calls, all accepted, all 30 receipts recorded with outcome `ok`.
- [ ] **Bedrock IAM** (on hold since 2026-12-29, D15): exact ARN form for the policy. The form for the default project was seen only in a search summary; confirm it in the AWS documentation before writing the policy.
- [ ] **Bedrock request shape** (on hold since 2026-12-29, D15): nothing has been run. The first real call (first task of S7b) validates `outputConfig.textFormat`, block selection by type, `maxTokens` and the timeout.
- [x] `maxTokens` value that covers thinking plus output, and the margin of the local input estimate. Settled 2026-12-30: 16,000 and 2,000 are kept. Observed maxima over 31 completed calls: 1,535 output tokens and 2,694 input tokens; the estimate stays above the real input.
- [ ] SAT catalog codes for travel expenses and tax refunds as other payments (S5a).
- [ ] Spec tension: `receipt-extraction` lists total earnings and total deductions as required, while `receipt-validation` counts an absent total as zero. Both are applied: the arithmetic uses zero and the absent total still goes to review. Corpus receipts always print both.
- [ ] Authoritative source for the RFC mod 11 character table.
- [x] Same extracted text on Windows and Linux from `pypdfium2`. Confirmed on 2026-12-29 in a Linux container: same manifest and same results table, byte for byte. The manifest hash test detects drift.
- [ ] Coverage gate behavior with zero statements in S1.
- [ ] Rulesets: per-branch merge methods; repository visibility (user action).
- [ ] RapidOCR accuracy on Spanish receipts and its Python 3.12 wheels (S9).

**Closed**:

| Question | Answer |
|---|---|
| Net pay formula | Verified 2026-12-22 against the SAT payroll filling guide (CFDI 4.0 / nomina 1.2, revision 8, 16 Jan 2026): `SubTotal = TotalPercepciones + TotalOtrosPagos`, `Descuento = TotalDeducciones`, `Total = SubTotal - Descuento` |
| Required fields | The table in the `receipt-extraction` spec |
| `LineTotalsRule` | Now the spec requirement "Line sums match totals" |
| Bedrock API, schema `$defs` and `$ref`, model, prices | Documented on 2026-12-22; see Extraction. The hand-written schema fallback is dropped |
