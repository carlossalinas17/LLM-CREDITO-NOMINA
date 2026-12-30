# Exploration: m2-policy-rag (Milestone 2, due 2026-12-30; explored 2026-12-29)

Method: code read, library facts checked on the web. Nothing was run: no retrieval quality was measured and no package was installed. Line counts are forecasts of production code.

## Recommendation in short

- **Retriever**: BM25 in about 60 lines of our own code, with Spanish stemming, behind a `PassageRetriever` port. No embeddings and no FAISS before the cut line.
- **Answer**: the LLM returns an answer plus `{passage_id, quote}` citations as structured output. Code publishes it only when every quote exists in a passage that was sent.
- **Evaluation**: 20 frozen questions (14 answerable, 6 not), recorded once and replayed, published in the existing README block.
- **Cut line**: slices R1 to R5. Local embeddings (R6) come after it, as a measured comparison.

## 1. Current state

`data/synthetic/` has no credit policy. It holds `manifest.json`, `recordings/` and the git-ignored `corpus/`. The policy exists only as code: `CAPACITY_POLICY` in `app/settings.py`.

### Reusable

| Piece | Where | Use in M2 |
|---|---|---|
| Evidence check: NFC, collapsed whitespace, no match that cuts a number | `_normalize`, `_prints` in `app/core/validation/evidence_rule.py` | The citation check. Both are private: move them to a shared core module, no behavior change |
| Failures as typed values | `app/core/ports.py`: `ReadFailure`, `ExtractionRejected`, `RejectionCode` | Same pattern for a rejected answer |
| Withheld result with reasons | `CapacityWithheld` in `app/core/capacity.py` | Model for an answer that is not shown |
| Call metadata | `ExtractionMeta` in `app/core/receipt.py` | Reuse as is; renaming it touches 18 callers |
| Accent folding | `folded_words` in `app/core/words.py` | Fact matching; tokenizing after stemming |
| Spend guard and ledger | `app/infrastructure/spend_guard.py` | Unchanged; same ledger |
| Anthropic call | `AnthropicExtractor.extract`, `_text_of` in `app/infrastructure/anthropic_extractor.py` | Extract the shared reserve, call, time and settle steps |
| Approval and clients | `approve`, `anthropic_client` in `eval/wiring.py` | Unchanged |
| Atomic write | `replace_text` in `app/infrastructure/atomic_file.py` | Unchanged |
| `Share`, `Cost`, `Latency`, `_cost`, `_latency` | `eval/metrics.py` | Reuse; make the two helpers public |
| README block | `replace_table` in `eval/table.py` | Unchanged |

### Needs a change

- `RecordingStore` and `Recording` (`app/infrastructure/replay_extractor.py`) are typed to `RawExtraction`. Make the store generic; existing recordings must still parse unchanged.
- `publish_results` (`eval/publish.py`) knows only receipts.
- `_require_paid_calls` matches recordings to ledger calls one to one by model and token counts. Receipts and questions share the ledger, so they must be matched in one pass, or one call could pay for two recordings.
- `eval/__main__.py`: `record` covers only receipts.
- `tests/unit/evaluation/test_table.py`: its `data` fixture copies only the manifest and the recordings; it also needs the policy files.

### Missing

Policy document, question set, passage model, retriever, answer writer, citation check, question use case, RAG metrics and table.

### Process state

`openspec/specs/` is empty: M1 is released but not archived. M2 should therefore add new capabilities only (`policy-questions`, `policy-evaluation`), or M1 should be archived first.

## 2. Retrieval

The corpus is one document of about 28 clauses.

| | A. Own BM25 + Snowball | B. Local embeddings, exact cosine | C. Hybrid A + B |
|---|---|---|---|
| Dependencies | `snowballstemmer` 3.2.1: pure Python, 116 KB, no dependencies | `fastembed` 0.10.0, which pulls `onnxruntime` 1.32.0 (cp312 wheels: 16.7 MB Windows, 27.8 MB Linux), numpy, tokenizers, huggingface-hub, pillow and others; plus a 220 MB model download | Both |
| Python 3.12, Windows and Linux | Yes | Yes, wheels exist for both | Yes |
| Determinism in CI | Full; the live path is the tested path | Only with committed vectors; CI does not run the model | As B |
| Spanish | Stemming covers inflection; synonyms are missed | The model lists Spanish and handles paraphrase better in principle; not measured here | Best in principle |
| Limits | A question with no shared word finds nothing | Model input limit of 128 tokens: longer clauses may be cut | Fusion to tune with 14 questions |
| Milestone 3 | Nothing to add to the Lambda image | Runtime and model in the image, slower cold start | As B |
| Production code | ~130 lines | ~200 lines | ~350 lines |

**Rejected outright**

- `sentence-transformers` 6.3.0: needs torch, transformers, scipy and scikit-learn.
- `rank-bm25`: last release in 2022, and needs numpy for a formula that takes a few lines.
- Voyage AI, which Anthropic's documentation points to for embeddings: another account and key.
- The whole policy in the prompt: it would work at this size, but it proves no retrieval. The README should admit this.

**FAISS: not worth it now.** It adds a 17 to 20 MB wheel plus numpy to search about 30 vectors, where an exact loop is instant. It becomes reasonable with thousands of passages, behind the same port.

**Recommendation: A.** It is the only option where CI runs exactly what the demo runs, and it leaves the day for citations, refusals and metrics, which are what the demo must prove. BM25 plus generation is legitimately RAG. The README must say "lexical retrieval (BM25)" and must not say "semantic" or "vector search".

**Ports.** The use case depends on one port, `PassageRetriever`. `TextEmbedder` and `VectorIndex` arrive with their first implementation (R6), composed inside a dense retriever. A Bedrock adapter can then be added without touching the domain. This departs from the port list in `AGENTS.md`, which must be updated.

**Details for the design**

- Stem before removing accents, because the Spanish stemmer expects accented text.
- Remove stopwords, index the heading with the text, break ties by clause id, send the top 5.
- No score threshold: 20 questions cannot calibrate one.

## 3. Citations and "not in the policy"

**Native Anthropic citations are rejected.** They guarantee valid pointers, but the API returns a 400 error when they are combined with structured outputs, which M1 relies on. They would also move the guarantee from our code to one provider.

**Contract**: the LLM receives the question and the passages, and returns `{answer: string | null, citations: [{passage_id, quote}]}`.

**Checks in code, in this order**

1. The retriever found nothing: "not in the policy", and the LLM is not called.
2. The response breaks the schema or was cut: withheld.
3. `answer` is null: "not in the policy".
4. There is no citation: withheld.
5. A `passage_id` is not among the passages sent: withheld.
6. A quote is too short, or is not in that passage under the M1 evidence comparison: withheld.
7. A number in the answer is in none of its quotes: withheld. This stops invented or computed figures.

**Three outcomes, not two**: `Answered`, `NotInPolicy` and `AnswerWithheld(reason)`. A failed citation does not prove that the policy is silent, so the system must not claim it is.

**What code cannot guarantee**: that a real quote supports the answer. A true but irrelevant quote passes. This is measured (section 4) and stated in the README.

**Two rules for the prompt**

- Copy figures as digits and do not mention clause numbers in the answer; otherwise check 7 withholds good answers.
- A question that needs a calculation gets null. The capacity is computed by code from a receipt, never by the LLM.

Logs carry a question hash, outcome codes and counts, never the question: an analyst could type personal data in it.

## 4. Evaluation

**Question set**: `data/synthetic/policy/questions.json`, committed before the prompt.

| Kind | Count | Expected |
|---|---:|---|
| Answerable, wording close to the policy | 7 | Accepted clause ids and required facts |
| Answerable, paraphrased | 7 | Same |
| Unanswerable, related topic but the fact is absent | 4 | Not answered |
| Unanswerable, unrelated | 1 | Not answered |
| Needs a calculation | 1 | Not answered |

Each fact is a short string with accepted variants, matched by code. Questions must have a factual answer, not an open explanation.

**Metrics**, shown as counts because one question is 5 points of 20:

| Metric | Definition |
|---|---|
| Clause retrieved (hit@5) | Answerable questions with an accepted clause among the 5 sent |
| Correct answers | Answered, every fact present, and an accepted clause cited |
| Answerable but not answered | `NotInPolicy` or `AnswerWithheld` |
| Correctly not answered | Unanswerable questions with no answer shown |
| **Wrong and shown** | Answered when it should not be, or without the expected facts or clause. Headline, like M1's wrong and not sent to review |
| Valid citations before the check | Citations of the model that pass checks 5 and 6. After the check it is 100% by construction, so publishing that would mean nothing |
| Cost and latency per question | From the recordings, as in M1 |

An LLM judge is rejected: it adds cost, variance and a second thing to validate.

**Record and replay**

- File `recordings/policy-answers.jsonl`. Key: hash of the exact user message (question plus passages in order), prompt version and model id. Any change to the policy, the splitting, the number of passages or the retriever then makes the affected recordings stale.
- **Consequence**: freeze the policy, questions, retriever and prompt before the paid run.
- Command: `record` gains a selector for receipts or policy; receipts stay the default.

**README**: render the RAG section inside the existing `results` markers, after the M1 tables. One block means one comparison, so `replace_table` and the meaning of `run --check` do not change. A missing policy recording fails the whole run and leaves the README untouched.

**Estimated cost of the run**: about USD 0.01 for 20 questions, assuming about 1,500 input and 400 output tokens each. M1 averaged USD 0.000688 per receipt, and the ledger holds about USD 0.04 of the USD 5 limit.

## 5. The policy document

`data/synthetic/policy/politica-credito.md`, in Spanish, about 28 numbered clauses of at most 80 words. One clause is one passage, so a citation is a clause number plus its quote.

**Clauses that must match the code**

| Clause | Source |
|---|---|
| Cap of 40% of net pay plus current loan discounts, minus those discounts, never below zero | `CAPACITY_POLICY`, `discount_capacity` |
| Computed per pay period, never converted to a month | `app/core/capacity.py` |
| Current loans: codes 009, 010 and 011; code 004 only by its concept | `CAPACITY_POLICY` |
| Savings, dues and insurance are not counted as loans by their name | Comment in `app/settings.py` |
| No amount for extraordinary payroll or with a required field in review | `WithheldReason` |
| Rounded once to the cent | `Money.times_basis_points` |
| Example: net 10,000.00 and loans 2,000.00 give 2,800.00 | M1 `discount-capacity` spec |

A test must read the percentage, codes and example from the document and compare them with `CAPACITY_POLICY` and `discount_capacity`, so the two cannot drift.

**Invented clauses**: purpose, eligibility, minimum tenure, amounts, terms, rate, documents and their age, early payment, late payment, refinancing, cancellation, clarifications, who decides.

**Constraints**

- State that the policy is fictitious. No lender, no real law or article, no real contact details.
- Say that the calculation does not approve a loan.
- Ask for one receipt, as the demo does.
- Leave out on purpose what the unanswerable questions ask, for example guarantor, life insurance and maximum age.

## 6. Slices

| Slice | Scope | Forecast | Depends on |
|---|---|---:|---|
| R1 | Policy, questions, clause parser, consistency test with `CAPACITY_POLICY` | ~170 | None |
| R2 | Shared evidence check, answer types, two ports, citation rules, use case with fakes | ~230 | R1 |
| R3 | BM25 retriever, hit@5 | ~130 | R1; ports of R2 |
| R4 | Prompt and schema, Anthropic writer, generic recording store, `record` for the policy. Ends with the approved paid run | ~330 | R2, R3 |
| R5 | Metrics, README section, `--check`, `AGENTS.md` update | ~260 | R4 with recordings |
| **CUT LINE** | **R1 to R5 is the minimum presentable Milestone 2, released as v0.2.0** | **~1,120** | |
| R6 | Local embeddings with committed vectors; hit@5 beside BM25 | ~200 | R3 |
| R7 | Bedrock answer writer, tested with a stub | ~90 | R4 |

- **Cut order**: R7, then R6. Below the line, do not cut the citation checks, the unanswerable questions or "wrong and shown".
- R6 needs no paid call and does not invalidate the recordings while BM25 stays in the answer path. If embeddings must be in that path, R6 has to land before the paid run.
- Not in this change: a question command or screen. Milestone 3 exposes the use case.
- **Does it fit in one day?** Writing the code is not the constraint. Five PR merges, the review of the policy text and the paid run all wait on the user.

## 7. Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| The paid run is late: R5 cannot publish, because fake responses are refused | Medium | Ask for approval when R3 is merged |
| BM25 misses paraphrases | Medium | hit@5 is free to measure before the paid run; adjust stemming or passage count then, not after |
| Check 7 withholds good answers | Medium | Prompt rules; the count of answerable but not answered shows it |
| The author wrote the policy, the questions and the prompt | High | Freeze and commit the questions first; state it in the README |
| Prompt tuned on the published questions | Medium | Try the prompt on 3 or 4 separate questions; state how many runs were made |
| Refactoring the M1 store or the Anthropic call breaks M1 | Low | Existing tests, and `run --check` must give the same M1 table |
| A reader expects embeddings in a RAG | Medium | Explain the choice and the corpus size in the README; R6 if time allows |

## Decisions for the user

1. **Retrieval**: is BM25 acceptable for the presentation, or must embeddings be in the answer path? Recommended: BM25, with R6 as a comparison.
2. **Policy content**: approve the invented figures (tenure, amounts, terms, rate) before the freeze.
3. **Paid run**: approve about 20 calls, plus 3 or 4 trial calls, under the same ledger and the remaining USD 5. That limit was approved for Milestone 1.
4. **Withheld answers**: approve a message different from "not in the policy", for example that the answer could not be backed by the document.
5. **Archive M1 before M2 specs?** Recommended, because `openspec/specs/` is empty.

## Ready for proposal

Yes. Only decision 1 changes the scope; the proposal can assume BM25 and mark it as pending confirmation.

## Sources

- PyPI: [snowballstemmer](https://pypi.org/project/snowballstemmer/), [fastembed](https://pypi.org/project/fastembed/), [onnxruntime 1.32.0](https://pypi.org/project/onnxruntime/1.32.0/), [faiss-cpu 1.16.1](https://pypi.org/project/faiss-cpu/1.16.1/), [rank-bm25](https://pypi.org/project/rank-bm25/), [sentence-transformers](https://pypi.org/project/sentence-transformers/)
- Models: [fastembed supported models](https://qdrant.github.io/fastembed/examples/Supported_Models/), [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), [SBERT pretrained models](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html)
- Anthropic: [Citations](https://platform.claude.com/docs/en/build-with-claude/citations), [Embeddings](https://platform.claude.com/docs/en/build-with-claude/embeddings)
