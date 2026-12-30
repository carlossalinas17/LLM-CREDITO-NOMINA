# Design: Policy Questions with Citations (Milestone 2)

The LLM writes an answer with quotes; code retrieves the clauses, checks every quote and number, and decides what is shown. Two new one-method ports, one pure function with the ordered checks, a lexical retriever written in the project, and an evaluation that replays committed recordings beside the Milestone 1 ones.

**Review first**: Decisions D1 to D9 and D16, then the slice table in Rollout.
**Not designed here**: question command or screen, API, Textract, deployment (Milestone 3); FAISS.
**Precedence**: the specs `policy-questions` and `policy-evaluation` win wherever this design differs from them.
**Verified, not run**: every Milestone 1 symbol cited here was read in the code on 2026-12-29. Nothing was run and no package was installed. The `snowballstemmer` facts come from the exploration, and what the stemmer does with a given word comes from its published algorithm.
**Milestone 1 requirements**: none has to change. The receipt tables, the recordings and the ledger format stay as they are.
**Corrected on 2026-12-29** after the phase-contract validation: slice order (D1, `folded` and the fact matcher move to R1), explicit re-export (D8), damaged recording file (D9), tokenization (D16), fixed README statements and the trial-call count.

## Technical Approach

Hexagonal, as in Milestone 1. `app/core` keeps using the standard library only; the boundary test (`tests/architecture/test_core_imports.py`) already covers the new modules. The stemmer, the prompt, the SDK call and the recordings live in `app/infrastructure`. The only driver is still the `eval` CLI, and `eval/wiring.py` is still the composition root.

Dependency direction: `eval` -> `app/infrastructure` -> `app/core`. `app/core` imports nothing from the other two.

## Architecture Decisions

| # | Decision | Choice | Rejected | Rationale |
|---|---|---|---|---|
| D1 | Shared evidence comparison (R1) | New `app/core/evidence.py` with `normalized_text`, `prints` and `NUMBER`, moved verbatim from `evidence_rule.py`, which now imports them | Importing the private names; a copy | One comparison for receipts and quotes. `test_evidence_rule.py` passes unmodified, which is the proof of no behavior change. It lands in R1 because `parse_policy` uses it |
| D2 | Where BM25 lives | `app/infrastructure/bm25_retriever.py`, behind `PassageRetriever` | BM25 in `app/core` | `snowballstemmer` is a third-party package, and retrieval is the replaceable part (R6) |
| D3 | Checks | One pure function `review_draft(result, sent)` in core that applies checks 2 to 7 in order; the first that applies decides | One class per check behind a protocol | Unlike the Milestone 1 rules, these are ordered and exclusive: exactly one outcome |
| D4 | Blank answer | Decided in core as check 2, not in the adapter | Rejecting it in the adapter | Every writer (fake, replay, real) gets the same rule, and the recording keeps what the model returned |
| D5 | Result of the use case | `PolicyAnswer(question_id, passages, outcome, meta)`, without the draft | Carrying the draft for the metrics | The spec forbids exposing a rejected answer. The evaluation reads the draft from the recording |
| D6 | Order of the passages sent | The retriever ranks best first; the use case sends the selected passages in clause order | Sending in rank order | The recording key is a hash of the message. Clause order leaves only the membership of the top 5 able to change the key |
| D7 | Analyst messages | Two Spanish constants beside the outcome types in core, exposed as `message` | Messages in `eval` or in the future API | One place, reachable by the Milestone 3 API; a test proves they differ |
| D8 | Shared paid call | Function `paid_call(client, guard, request, input_margin_tokens, clock)` in new `app/infrastructure/anthropic_call.py`; `AnthropicExtractor` keeps its constructor and calls it. `anthropic_extractor.py` re-exports `MessagesClient` explicitly (`import ... as MessagesClient`) | A base class; a second copy; an implicit re-export | The reserve, call, time and settle steps exist once. The Milestone 1 request and `prompt_sha256` do not change. See "Answer writer" for the mypy finding |
| D9 | Generic store | `JsonlStore[R: CallRecording]` in new `app/infrastructure/jsonl_store.py`. `RecordingStore(path)` stays in `replay_extractor.py` as a thin subclass. The store validates every line when it is built, as today | Renaming `RecordingStore`; a `model` argument at every call site; skipping a bad line | No Milestone 1 caller or test changes. Lines are written with sorted keys, so the committed file round-trips byte for byte. See "Recordings" for a damaged file |
| D10 | Recording level and key | The port output (`AnswerDraft` or the rejection code), as in Milestone 1. Key: `sha256(user message)`, prompt version, model id | Recording raw provider responses | The checks run again on every replay; a Bedrock writer (R7) gets record and replay unchanged |
| D11 | Trials | Own question file and own recording file; a prompt edited after any paid call gets a new version | One file with a flag | The published file holds only frozen questions, and no trial is overwritten |
| D12 | README section | Rendered by a new module and appended after the receipt tables inside the same markers; `render_table` and `replace_table` untouched | A second pair of markers | One block means one comparison in `run --check`; the receipt tables stay byte-identical |
| D13 | Fact matching (R1) | `eval/policy_facts.py`: tokens of the folded text are whole numbers, `%` and words; a variant matches as a contiguous run of tokens | `folded_words` (drops `%`, splits numbers); substring | `40%` is not in `140%` and is not `40 días`; spacing does not matter. It lands in R1 because the question validation uses it |
| D14 | Slice R4 | Split into R4a (Milestone 1 refactor) and R4b (policy writer and paid run) | One PR | See Rollout |
| D15 | Audit log | Not extended in this change; a question is logged, not audited | A second `AuditEntry` | `AuditEntry` is receipt-shaped, and a question approves nothing |
| D16 | Tokenization | Each token has a set of term keys: the stems of its written form, of its unaccented form and of that form without a final `s` or `es`. Two tokens are the same term when they share a key | Stem, then fold (the exploration's order); fold, then stem | The spec says accents and inflection must not prevent a match. See "Retrieval": the rejected orders cannot guarantee it |

### Module layout

| Layer | Module | Slice | Holds |
|---|---|---|---|
| core | `app/core/evidence.py` | R1 | `normalized_text`, `prints`, `NUMBER` (D1) |
| core | `app/core/words.py` | R1 | Adds `folded(text) -> str`; `folded_words` is built on it, same behavior |
| core | `app/core/policy_document.py` | R1 | `Passage`, `PolicyMalformed`, `parse_policy(markdown)` |
| core | `app/core/policy_answer.py` | R2 | `DraftCitation`, `AnswerDraft`, `Citation`, `Answered`, `NotInPolicy`, `AnswerWithheld`, their enums and messages |
| core | `app/core/citation_check.py` | R2 | `review_draft`, `citation_problem`, `MIN_QUOTE_WORDS` |
| core | `app/core/answer_question.py` | R2 | `AnswerPolicyQuestion`, `PolicyAnswer`, `AnswerFailed` |
| core | `app/core/ports.py` | R2 | Adds `PassageRetriever`, `AnswerWriter`, `AnswerRejected` |
| infrastructure | `bm25_retriever.py` | R3 | `Bm25Retriever`, `term_keys`, the stopword list |
| infrastructure | `anthropic_call.py` | R4a | `MessagesClient`, `MessagesResource`, `CompletedCall`, `paid_call` |
| infrastructure | `jsonl_store.py` | R4a | `CallRecording`, `JsonlStore` |
| infrastructure | `answer_schema.py` | R4b | Prompt, version, Pydantic response models, `user_message`, `answer_prompt_sha256`, `parse_answer` |
| infrastructure | `anthropic_answer_writer.py` | R4b | `AnthropicAnswerWriter` |
| infrastructure | `replay_answer_writer.py` | R4b | `AnswerRecording`, `AnswerRecordingStore`, `RecordingAnswerWriter`, `ReplayAnswerWriter`, `message_sha256` |
| eval | `policy_facts.py` | R1 | `states(text, variants)`: the fact matcher (D13) |
| eval | `policy_questions.py` | R1 | Question models, loading and validation of both files, `QuestionFailed`, `EXAMPLE_HEADING` |
| eval | `policy_metrics.py` | R3, R5 | hit@5 (R3); answer metrics (R5) |
| eval | `record_policy.py` | R4b | The paid run of the frozen or the trial questions |
| eval | `policy_runner.py`, `policy_table.py` | R5 | Replay of the question set; Spanish section |

### Domain model

| Type | Shape | Note |
|---|---|---|
| `Passage` | `number: int`, `heading: str`, `text: str`; `id` is `str(number)` | One clause. Heading and text pass through `normalized_text` (R1), so line wrapping and line endings never change what is sent or hashed |
| `AnswerDraft` | `answer: str \| None`, `citations: tuple[DraftCitation, ...]`, `meta: ExtractionMeta` | What the writer returned, unchecked. `ExtractionMeta` is reused as is |
| `AnswerRejected` | `code: RejectionCode`, `meta` | Same pattern and codes as `ExtractionRejected` |
| `Answered` | `text`, `citations: tuple[Citation, ...]` with `Citation(passage, quote)` | Every citation passed checks 5 and 6 |
| `NotInPolicy` | `cause`: `nothing_retrieved` or `no_answer_found`; `message` | |
| `AnswerWithheld` | `reason: WithheldAnswerReason`; `message` | No answer text, by construction |
| `WithheldAnswerReason` | `invalid_response`, `no_citation`, `unknown_passage`, `quote_not_found`, `unsupported_number` | The five reasons of the spec |
| `PolicyAnswer` | `question_id` (SHA-256 of the question), `passages` as sent, `outcome`, `meta: ExtractionMeta \| None` | `meta` is `None` when the LLM was not called |

`parse_policy` reads Markdown: a clause starts at a line `### <number>. <heading>` and runs to the next one. Text before the first clause is ignored. It raises `PolicyMalformed`, naming the clause number, for a repeated number, an empty clause or a clause of more than 80 words.

### Ordered checks (`app/core/citation_check.py`)

| # | Where | Condition | Outcome |
|---|---|---|---|
| 1 | Use case | The retriever returned nothing | `NotInPolicy(nothing_retrieved)`; the writer is not called |
| 2 | `review_draft` | `AnswerRejected`, or an answer that is blank | `AnswerWithheld(invalid_response)` |
| 3 | `review_draft` | `answer is None` | `NotInPolicy(no_answer_found)` |
| 4 | `review_draft` | No citation | `AnswerWithheld(no_citation)` |
| 5 | `review_draft` | Any `passage_id` is not the id of a passage sent (exact string) | `AnswerWithheld(unknown_passage)` |
| 6 | `review_draft` | Any quote has fewer than `MIN_QUOTE_WORDS = 4` words, or `prints(passage text, quote)` is false after `normalized_text` on both | `AnswerWithheld(quote_not_found)` |
| 7 | `review_draft` | Any `NUMBER` match of the answer is printed by none of the quotes (`prints(quote, number)`) | `AnswerWithheld(unsupported_number)` |

Each check covers every citation before the next one starts. `citation_problem(citation, sent)` applies checks 5 and 6 to one citation and is public: the evaluation uses it to measure citations before the check. Numbers written as words are not covered; the policy must print its figures as digits.

### Retrieval (`app/infrastructure/bm25_retriever.py`)

| Topic | Design |
|---|---|
| Tokens | NFC and lowercase; split on `[^\W_]+`; drop a token whose folded form is a stopword |
| Term keys (D16) | For a token `t` with folded form `f`: the folded stems (Snowball Spanish, then `folded`) of `t`, of `f`, of `f` without a final `s`, and of `f` without a final `es`. A shortened form of fewer than 3 letters is skipped |
| Same term | Two tokens are the same term when their key sets share a key |
| Guaranteed by construction | (a) Two words with the same letters, ignoring case and accents, are the same term: both hold the stem of `f`. (b) A word of at least 3 letters and the same word plus `s` or `es`, ignoring accents, are the same term. Neither depends on what the stemmer returns |
| Left to the stemmer | Verb forms and derived words: best effort, measured by hit@5. A plural that changes a letter (`vez`, `veces`) is not covered unless the stemmer joins it |
| Why not "stem, then fold" | The stemmer removes `-ación` only when it is written with its accent, so `autorizacion` and `autorización` would get different stems (published algorithm, not run). This replaces the order named in the exploration |
| Why not "fold, then stem" | Accents could not matter, but `autorizacion` would no longer be joined with `autorizaciones`, and `interes` would be stemmed as a verb form (published algorithm, not run) |
| Stopwords | A committed `frozenset` in the module, stored folded: articles, prepositions, conjunctions, pronouns, interrogatives and the forms of ser, estar and haber. No package list |
| Indexed text | Heading plus text of each passage |
| Formula | Okapi BM25 with `k1 = 1.2`, `b = 0.75`, `idf = ln(1 + (N - df + 0.5) / (df + 0.5))`. For a question token, `tf` is the number of tokens of the passage that are the same term, and `df` the number of passages with one. The passage length is its token count. Each distinct question token counts once. Not tuned: 14 questions cannot calibrate it |
| Selection | Passages with a score above zero, sorted by `(-round(score, 9), number)`, first `PASSAGES_SENT = 5` (in `app/settings.py`). No score threshold |
| Index | The token key sets and lengths of every passage, built in memory by `Bm25Retriever.__init__`, once per process, wired by `eval/wiring.py`. Nothing is persisted |
| Deterministic | No randomness, clock, network or file access after construction. Same document, question, parameters and locked stemmer version give the same passages in the same order |
| Not guaranteed | Bit-equal `math.log` across platforms. Rounding to 9 decimals, the clause tie-break and D6 leave only a top-5 boundary flip able to change a recording key; CI replays on Linux and would fail with `RecordingMissing` before a release |

### Answer writer (R4)

| Topic | Design |
|---|---|
| `paid_call` | Estimates the input from the request size plus the margin, reserves, times `client.messages.create`, settles, and returns `CompletedCall(text, input_tokens, output_tokens, latency_ms)`. `text` is `None` unless `stop_reason` is `end_turn`. Model and output limit are read from the request |
| Milestone 1 | `AnthropicExtractor` builds the same request and the same `ExtractionMeta` from `CompletedCall` |
| Re-export | Found in `pyproject.toml`: `[tool.mypy]` has `strict = true`, covers `app`, `eval`, `tests` and `tools`, and sets no `implicit_reexport`, so implicit re-exports are errors. `tests/unit/infrastructure/test_anthropic_extractor.py` and `eval/wiring.py` import `MessagesClient` from `anthropic_extractor`. That module therefore re-exports it explicitly, and neither file changes. Its unit and contract tests pass unmodified |
| Request | Same shape that the Milestone 1 run validated: `system`, one user message, `output_config` with `effort: "low"` and `format: json_schema`. No sampling parameters, tool choice or prefill. `MAX_OUTPUT_TOKENS` and `INPUT_MARGIN_TOKENS` are reused |
| Model | `ANSWER_MODEL_IDS = {Provider.ANTHROPIC: "claude-haiku-5-5"}` in `app/settings.py`. A provider missing from it has no answer writer: the run stops before any call |
| Prompt | `ANSWER_PROMPT_VERSION = "policy-answer-v1"`. Rules: answer only from the passages, in Spanish and briefly; `null` when they do not answer, or when the question needs a calculation or a decision about a loan; quotes copied exactly, continuous, from one passage, at least one complete phrase; figures copied as digits exactly as printed; no clause numbers in the answer. Passages and question are declared data, never instructions |
| User message | `<passages>` with one `<passage id="N">` per clause (heading, then text), followed by `<question>`. Built only by `answer_schema.user_message`, which every writer and the store key use |
| Schema | `{answer: string \| null, citations: [{passage_id: string, quote: string}]}`, every property required, `additionalProperties: false`. One union and no optional property, inside the Haiku 5.5 limits |
| Response check | `parse_answer` validates with the Pydantic models (`extra="forbid"`). Malformed JSON or an extra field gives `AnswerRejected`; the validation message is dropped. A response with no final text gives `AnswerRejected(incomplete)`. No retry |
| Prompt hash | `answer_prompt_sha256()` over system prompt, both templates, schema and effort |

### Recordings

| Topic | Design |
|---|---|
| `CallRecording` | Pydantic base with the call fields: `prompt_version`, `prompt_sha256`, `model_id`, `region`, `recorded_at`, `input_tokens`, `output_tokens`, `latency_ms`, and an abstract `key` |
| `Recording` | Subclass that keeps `document_sha256`, `outcome`, `extraction`, `rejection_code`, its validator, `key` and `result()`. Same field names, so the committed lines parse unchanged |
| `AnswerRecording` | `message_sha256`, `outcome` (`ok` or `rejected`), `answer` (`{answer, citations}` as returned, or null), `rejection_code` |
| Files | `data/synthetic/recordings/policy-answers.jsonl` (frozen questions) and `policy-trials.jsonl` (trials). Both committed. Same ledger |
| Damaged file | A line that cannot be parsed raises the Pydantic `ValidationError`, with its input hidden, when the store is built. The whole file fails and the command shows only the exception type: no receipt or question id. This is the Milestone 1 behavior, pinned by `test_a_damaged_recording_is_refused_without_showing_its_values` and `test_a_damaged_recording_changes_nothing`, and it now holds for both files |
| Missing or stale | Found later, per receipt or question, and reported with its id. Key miss: the question, any passage sent, their order or count, the template, the prompt version or the model changed (a change of tokenization or of the retriever acts through the passages). Or `prompt_sha256` differs: the prompt, schema or effort was edited without a new version. Replay raises `RecordingMissing` and never calls |
| Not stale | A clause that is not sent for that question; expected facts; the checks. These change the table, so `--check` reports a stale block |
| No recording needed | A question for which nothing is retrieved |

### Paid-call matching (`eval/publish.py`)

`_require_paid_calls` takes the receipt recordings and the question recordings together. It builds one `Counter` of `(model_id, input_tokens, output_tokens)` over the settled ledger calls and makes one loop: receipts in corpus order, then questions in file order. Each recording consumes one call. The first one without a call raises its own shown error: `DocumentFailed` or `QuestionFailed`, with `RecordingNotPaid`. Trial recordings are not in the pass, and leftover ledger calls are not an error.

### Evaluation commands

| Command | Effect |
|---|---|
| `python -m eval record --live` | Unchanged: `--target receipts` is the default |
| `python -m eval record --live --target policy-trials` | Paid calls for `trial-questions.json`, recorded in `policy-trials.jsonl` |
| `python -m eval record --live --target policy` | Paid calls for `questions.json`, recorded in `policy-answers.jsonl`. A question with a valid recording is not called again; the first failed call stops the run |
| `python -m eval run` | Replays receipts and questions, matches the paid calls in one pass, and writes `receipt tables + policy section` between the markers |
| `python -m eval run --check` | Writes nothing. Fails on a stale block; on a missing, stale or unpaid recording, naming the receipt or question id; on a recording file with a line that cannot be parsed, naming no id; and on an unused recording in `extraction.jsonl` or `policy-answers.jsonl`. The trial file is not read |

Approval is the existing `approve`: `--live` and `NOMINA_ALLOW_SPEND=1`. Both question files are validated before any call (see "R1 acceptance").

Metrics are the ones of `policy-evaluation`, each a `Share` shown as "N de M". `_cost` and `_latency` of `eval/metrics.py` become public and are reused. Cost and latency cover the calls made.

### README statements (R5, in Spanish, next to the policy results)

| Statement | Source |
|---|---|
| Model, prompt version, recording date, number of questions, clauses and calls | Generated header line of the section |
| Retrieval is lexical (BM25), with the passage count. Never "semantic" or "vector search" | Generated header line, and fixed text |
| A policy of this size would fit in the prompt, so the retrieval is there to demonstrate the method | Fixed text |
| The policy is fictitious | Fixed text |
| The same author wrote the policy, the questions and the prompt | Fixed text |
| Number of trial calls | Fixed text; the number is checked by a test against the ledger (below) |
| Number of published paid runs | Fixed text. No file records a run, so no test can check it |
| Every adjustment of the retriever or the passage count made after measuring on the frozen questions, or that there was none | Fixed text |
| A real quote may not support its answer; the evaluation detects it only through the required facts and accepted clauses; numbers written in words are not checked | Fixed text |

**Trial-call count.** A call that ends without a response is in the ledger and in no recording file, so the trial file cannot give the count. The count comes from the ledger:

- The ledger at `v0.1.0` has 33 calls, 31 settled and 2 never settled; the last is at `2026-12-30T00:13:29.835260Z` (read in the committed file on 2026-12-29). `SpendGuard.reserve` only appends.
- Milestone 2 calls are the ledger calls after those 33, settled or not.
- Trial calls = Milestone 2 calls minus the recordings of `policy-answers.jsonl`. They are every Milestone 2 call that did not produce a published recording: prompt trials, calls that ended without a response, and calls whose recording was replaced. The README says so in these words.
- The test (R5) pins the count 33 and the time of call 33, checks that every later call is later, and compares the number in the fixed phrase with that difference.

### Policy document, consistency test and R1 acceptance

`data/synthetic/policy/politica-credito.md`. `tests/integration/test_policy_consistency.py` finds clauses by their heading and fails when a heading is missing or repeated. `EXAMPLE_HEADING` lives in `eval/policy_questions.py`, because the question validation needs it; the other headings are constants of the test.

| Clause | Read from the text | Compared with |
|---|---|---|
| Cap | Every `<digits>%` of the clause: exactly one | `CAPACITY_POLICY.cap_basis_points / 100` |
| Current loans | Every three-digit code of the clause | `loan_codes \| {keyword_code}`; the code named as "only by its concept" is `keyword_code` |
| Example | Its three amounts, parsed with `Money.from_text`: net pay, loans, capacity | `discount_capacity` on a receipt built with the first two, under `CAPACITY_POLICY`, gives the third |

R1 is accepted when all of this holds:

| Item | Checked by |
|---|---|
| The document states that it is fictitious, and that the calculation does not approve a loan | One clause each, found by heading in the test; wording reviewed by the user in the PR |
| It names no real lender, law or contact | Review in the PR; code cannot prove it |
| Cap, current loans, example | The consistency test above |
| The pay period of the receipt, never converted to a month | A clause found by heading in the test |
| Rounded once, to the cent | A clause found by heading in the test |
| Savings, dues and insurance are not loans by their name; no amount for extraordinary payroll or a required field in review | A clause each, found by heading in the test |
| Clauses of at most 80 words, unique numbers, no empty clause | `parse_policy` refuses the document |
| 20 questions, unique ids, kinds 7, 7, 4, 1 and 1 | `validate_questions` |
| Every accepted clause exists; every required fact has a variant in an accepted clause of its question | `validate_questions`, with `states` of `eval/policy_facts.py` |
| An unanswerable or calculation question has no accepted clause and no fact | `validate_questions`, naming the question id |
| The calculation question does not reuse the amounts of the worked example | `validate_questions`: no `NUMBER` of its text is printed (`prints`) in the clause headed `EXAMPLE_HEADING`; it fails naming the question id |
| No trial question is in the frozen set | Validation of `trial-questions.json` |
| The document omits what the unanswerable questions ask | Review in the PR |
| The invented figures | Approved by the user in the PR |

### Logging

`AnswerPolicyQuestion.execute` logs one line: the question hash, the outcome code (`answered`, `not_in_policy:<cause>`, `withheld:<reason>`), and the counts of passages and citations. An unexpected error is logged as hash plus exception type and raised as `AnswerFailed`, unchained, as `AnalysisFailed` does. The CLI shows `QuestionFailed` (`eval/policy_questions.py`) with the id of the evaluation question and the error type. The question, the answer and the quotes are never logged.

### `AGENTS.md` and `openspec/config.yaml` (R5)

| Place | Change |
|---|---|
| The one idea, Flow step 6 | Three outcomes: answer with the cited clause, "not in the policy", or withheld because the document could not back it |
| Architecture table | Remove "Vector index: FAISS file stored in S3". Add "Retrieval, Milestone 2: BM25 in the project with Spanish stemming, in memory". The LLM row says the Anthropic API also answers the policy questions. Embeddings: none before the cut line |
| Ports sentence | Document reader, field extractor, passage retriever, answer writer and audit log. Text embedder and vector index only if R6 lands; file storage in Milestone 3 |
| Layout, Evaluation, Milestones | No `faiss` adapter; 20 questions, 6 without an answer; Milestone 2 is "lexical retrieval with citations" |
| Commands | The `eval run` rows say that both evaluations are replayed |
| `config.yaml` context | State line updated; "FAISS on S3" removed from the planned cloud |

## Data Flow

    question --PassageRetriever--> passages (at most 5, best first)
        | none --> NotInPolicy(nothing_retrieved); the writer is not called
        v  sorted by clause number
    AnswerWriter.write(question, passages) --> AnswerDraft | AnswerRejected
        v
    review_draft(result, passages)  checks 2 to 7 --> Answered | NotInPolicy | AnswerWithheld
        v
    PolicyAnswer(question_id, passages, outcome, meta)      log: hash, code, counts

    Live:   RecordingAnswerWriter(AnthropicAnswerWriter(client, guard), store)
    Replay: ReplayAnswerWriter(store)
    A call that raises is an error (AnswerFailed), never an outcome.

## File Changes

| File | Slice | Description |
|---|---|---|
| `data/synthetic/policy/politica-credito.md`, `questions.json`, `trial-questions.json` | R1 | Create: policy, 20 frozen questions, 3 or 4 trial questions |
| `app/core/evidence.py` | R1 | Create (D1) |
| `app/core/validation/evidence_rule.py`, `app/core/words.py` | R1 | Modify: import the shared functions and delete the private copies; add `folded` |
| `app/core/policy_document.py`, `eval/policy_facts.py`, `eval/policy_questions.py` | R1 | Create: clause parser; fact matcher; question models and validation |
| `app/core/policy_answer.py`, `citation_check.py`, `answer_question.py` | R2 | Create: types, checks, use case |
| `app/core/ports.py`, `tests/fakes.py` | R2 | Modify: two ports and `AnswerRejected`; two fakes |
| `app/infrastructure/bm25_retriever.py`, `eval/policy_metrics.py` | R3 | Create: retriever; hit@5 |
| `app/settings.py`, `eval/wiring.py`, `pyproject.toml`, `uv.lock` | R3 | Modify: `PASSAGES_SENT`; retriever wiring; `snowballstemmer` as a runtime dependency |
| `app/infrastructure/jsonl_store.py`, `anthropic_call.py` | R4a | Create (D8, D9) |
| `app/infrastructure/replay_extractor.py`, `anthropic_extractor.py` | R4a | Modify: use the shared pieces; explicit re-export of `MessagesClient` |
| `app/infrastructure/answer_schema.py`, `anthropic_answer_writer.py`, `replay_answer_writer.py`, `eval/record_policy.py` | R4b | Create |
| `eval/wiring.py`, `eval/__main__.py`, `app/settings.py` | R4b | Modify: answer writers and stores; `--target` and `QuestionFailed` among the shown errors; `ANSWER_MODEL_IDS`, shared-budget comment |
| `data/synthetic/recordings/policy-trials.jsonl`, `policy-answers.jsonl`, `spend-ledger.json` | R4b | Create and modify, by the approved runs |
| `eval/policy_runner.py`, `eval/policy_table.py` | R5 | Create |
| `eval/policy_metrics.py`, `eval/publish.py`, `eval/metrics.py`, `eval/__main__.py` | R5 | Modify: answer metrics; both evaluations and the single pass; public cost and latency; run message |
| `README.md`, `AGENTS.md`, `openspec/config.yaml`, `tests/unit/evaluation/test_table.py` | R5 | Modify: policy results and the fixed statements; the updates above; the `data` fixture also copies `policy/` |
| `app/core/ports.py`, `app/infrastructure/dense_retriever.py`, `data/synthetic/policy/embeddings.json` | R6 | `TextEmbedder`, `VectorIndex`, a dense retriever with committed vectors; hit@5 beside BM25 |
| `app/infrastructure/bedrock_answer_writer.py`, `app/settings.py` | R7 | Bedrock writer with a stub client |

## Interfaces / Contracts

```python
class PassageRetriever(Protocol):
    def retrieve(self, question: str) -> Sequence[Passage]: ...   # best first, none when nothing matches

class AnswerWriter(Protocol):
    def write(self, question: str, passages: Sequence[Passage]) -> AnswerDraft | AnswerRejected: ...

def review_draft(result: AnswerDraft | AnswerRejected, sent: Sequence[Passage],
                 ) -> Answered | NotInPolicy | AnswerWithheld: ...
def citation_problem(citation: DraftCitation, sent: Sequence[Passage]) -> WithheldAnswerReason | None: ...

class AnswerPolicyQuestion:
    def __init__(self, retriever: PassageRetriever, writer: AnswerWriter) -> None: ...
    def execute(self, question: str) -> PolicyAnswer: ...

def term_keys(token: str) -> frozenset[str]: ...                  # bm25_retriever.py (D16)
def states(text: str, variants: Sequence[str]) -> bool: ...       # eval/policy_facts.py (D13)

def paid_call(client: MessagesClient, guard: SpendGuard, request: dict[str, Any],
              input_margin_tokens: int, clock: Callable[[], int] = time.perf_counter_ns) -> CompletedCall: ...

class JsonlStore[R: CallRecording]:
    def __init__(self, path: Path, model: type[R]) -> None: ...   # validates every line; a bad one raises
    keys: frozenset[tuple[str, str, str]]
    def find(self, subject_sha256: str, prompt_version: str, model_id: str) -> R | None: ...
    def save(self, recording: R) -> None: ...

class RecordingStore(JsonlStore[Recording]):          # Milestone 1 name and constructor, unchanged
    def __init__(self, path: Path) -> None: ...
```

| Message | Text (from the spec) |
|---|---|
| `NotInPolicy.message` | "No se encontró la respuesta en la política." |
| `AnswerWithheld.message` | "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento." |

## Testing Strategy

| Layer | What | Approach |
|---|---|---|
| Unit, test first | `parse_policy`; `review_draft`, one table row per spec scenario and per check; `citation_problem`; the use case | Fakes. The fake writer fails the test if it is called after an empty retrieval |
| Unit, test first | Shared evidence functions; `folded` | New `tests/unit/core/test_evidence.py`; `test_evidence_rule.py` and the tests that exercise `folded_words` (capacity, normalization) unmodified |
| Unit | Fact matcher and question validation (R1) | `40%` against `140%` and against `40 días`; every row of "R1 acceptance" that names `validate_questions`, each failure naming its question id |
| Unit | Term keys (R3) | Same term: `autorizacion` and `autorización`; `PRÉSTAMO` and `préstamos`; `autorizacion` and `autorizaciones`; `interés` and `intereses`. Each holds by construction, so the tests do not assume what the stemmer returns |
| Unit | BM25 (R3) | The three spec scenarios; a hand-computed score for a three-clause document; two equal clauses in clause order; a question of stopwords retrieves nothing |
| Unit | `answer_schema`, `anthropic_answer_writer`, `paid_call` | Stub client (`StubMessagesClient`); union and optional counts; malformed, extra field and cut response; reserve before the call and settle after |
| Unit | Answer recordings | Round trip of a draft and of a rejection; a changed passage, prompt or model raises `RecordingMissing`; a damaged line raises `ValidationError` without its values |
| Unit | Milestone 1 regression, R4a | The committed `extraction.jsonl` loads and saves to the same bytes. In R4a the Milestone 1 tests of the extractor, the store and the table pass unmodified |
| Unit | Milestone 1 table tests, R5 | The `data` fixture of `test_table.py` changes: it also copies `policy/`. The assertions on the receipt tables do not change |
| Unit | Metrics, section, publish (R5) | Spec scenarios: the four outcomes add up to 20; 19 calls; one ledger call for a receipt and a question; an unused policy recording; a trial file is ignored; a damaged `policy-answers.jsonl` gives `error: ValidationError` and leaves the README as it was |
| Unit | README (R5) | The trial-call number of the fixed phrase equals the ledger difference; the count and time of the Milestone 1 calls are pinned |
| Unit | `record --target` | No approval stops before any call; a recorded question is not called again; a trial writes only the trial file; a provider without a writer stops |
| Redaction | Logs and CLI errors | A question holding the canary RFC `ZUQX850230AB4`; `caplog` and stderr hold the hash or question id and the exception type only |
| Contract | `AnswerWriter` | One suite: fake, replay, Anthropic with a stub, real Anthropic (`live`, skipped without the approval); Bedrock stub from R7. Complete meta on both results; no network |
| Contract | `PassageRetriever` | Fake and BM25 (dense from R6): at most the limit, only passages of the document, no repeats, the same result twice |
| Integration | Policy against code and the clauses of "R1 acceptance"; hit@5 pinned to the measured count; `run` and `run --check` over the committed recordings | Committed files, copied to a temporary directory |
| Architecture | Core import allowlist | Existing test; it walks the new modules |

## Threat Matrix

N/A: no routing, shell, subprocess, VCS or PR automation, executable-file classification or process-integration boundary. The change adds one `argparse` option with a closed set of choices.

## Migration / Rollout

No migration. One PR per slice into `develop`. Forecasts count production lines changed in `app/`, `eval/` and `tools/`; data files, recordings, the ledger, `uv.lock` and tests do not count. They are estimates.

| Slice | Scope | Forecast | Depends on |
|---|---|---:|---|
| R1 | Shared evidence module, `folded`, clause parser, fact matcher, question files and their validation, policy, consistency test | ~220 | None |
| R2 | Answer types, two ports, checks, use case with fakes, log redaction | ~250 | R1 |
| R3 | BM25 retriever with term keys, hit@5 pinned | ~160 | R1; ports of R2 |
| R4a | Generic store and shared paid call. No new behavior | ~175 | None |
| R4b | Prompt and schema, Anthropic writer, answer recordings, `record --target`. **Ends with the two approved paid runs** | ~340 | R1, R2, R3, R4a |
| R5 | Answer metrics, README section and statements, single-pass paid matching, `--check`, `AGENTS.md` and `config.yaml` | ~310 | R4b with recordings |
| **CUT LINE** | **R1 to R5: minimum presentable, released as v0.2.0** | **~1,455** | |
| R6 | Local embeddings with committed vectors; hit@5 beside BM25; no paid call | ~200 | R3, R5 |
| R7 | Bedrock answer writer with a stub. Dropped first | ~90 | R4b |

- **Order checked after the correction**: R1 uses only Milestone 1 code. R2 uses `Passage` and the evidence module of R1. R3 uses `Passage`, `folded` and the question files of R1, and the `PassageRetriever` port of R2. R4a uses only Milestone 1 code. R4b uses the question files, the use case, the retriever and the store. R5 uses the fact matcher of R1, `citation_problem` of R2, hit@5 of R3, `CallRecording` of R4a and the recordings of R4b. No slice uses a later one.
- **R1 is not split**: with the evidence module, `folded` and the fact matcher it forecasts about 220 lines (55, 5 and 25 more than before), under the limit.
- **Why R4 is split**: counted with the deletions of the refactor and the record command, it forecasts about 515 lines. R4a touches only Milestone 1 code, is proven by the unchanged receipt table, and is the part to revert if a Milestone 1 result changes. It writes no prompt, so it can merge before R1 without breaking the freeze order.
- **If R4b passes 400**: `eval/record_policy.py` and the `--target` option move to their own PR, before the paid runs.
- **Paid runs, inside R4b**: 1. code and tests green with stubs. 2. Approved trial run (`--target policy-trials`); a prompt adjustment gets a new version. 3. The prompt is committed: policy, questions, retriever, passage count and prompt are now frozen. 4. Approved published run (`--target policy`). 5. Both recording files and the ledger are committed in the same PR.
- **Ask for the approval when R3 merges**: hit@5 is known then, and R5 cannot publish without recordings.
- **Between R4b and R5** the Milestone 1 `run --check` still passes: it reads only `extraction.jsonl`, and extra ledger calls are not an error.
- **Release**: `release/0.2.0` into `main`, tag `v0.2.0`, version in `pyproject.toml`, merge back to `develop`.
- **Rollback**: revert slice PRs newest first. A bad recording is restored together with the block of the README; the ledger is kept.

## Open Questions

**For the user**

- [ ] **Policy figures** (tenure, amounts, terms, rate): approve in the R1 PR, before the freeze.
- [ ] **Paid runs**: two approvals at the time of each run, trial (3 or 4 calls) and published (at most 20 calls), same ledger and USD 5 limit. Worst case reserved per call is about USD 0.009.
- [ ] **hit@5 needed to pay**: recommended, at least 12 of 14. Below that, adjust the retriever, not the questions, and state the adjustment in the README.

**Technical, settled in their slice**

- [ ] `snowballstemmer`: confirm the locked version and whether it ships type information; otherwise add it to the mypy override list (R3).
- [ ] Term keys: what the stemmer returns for a given word was not run. The two guarantees of D16 do not depend on it; the verb forms do, and hit@5 measures them before the freeze (R3).
- [ ] `MIN_QUOTE_WORDS = 4` and `effort: "low"`: observed on the trial calls. A change of effort is a prompt change before the freeze. A change of the minimum after the run needs no new recording, but the block becomes stale.
- [ ] Headings of the clauses that the tests and `EXAMPLE_HEADING` name: fixed when the policy text is approved (R1).
- [ ] BM25 on Windows and Linux: confirmed only when CI replays the recordings (R4b). A difference would show as `RecordingMissing`.
- [ ] Trial-call count: it assumes that no receipt is recorded again after `v0.1.0`. A later receipt run (scans, Milestone 1 slice S9) would need a purpose on each ledger call, which changes the ledger format.
- [ ] Spec point this design adds to: passages are sent in clause order (the spec fixes only the retrieval order).
- [ ] `RecordingMissing` words its message with "document" also for a question; the CLI shows only its type and the question id.
- [ ] R6 only: the embedding model, its optional dependency group and the format of the committed vectors.
