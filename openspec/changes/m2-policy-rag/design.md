# Design: Policy Questions with Citations (Milestone 2)

The LLM writes an answer with quotes; code retrieves the clauses, checks every quote and number, and decides what is shown. Two one-method ports for the use case, one pure function with the ordered checks, a hybrid retriever behind the retrieval port (the BM25 of the project and a local embedding model, fused by reciprocal rank), and an evaluation that replays committed recordings and committed vectors beside the Milestone 1 ones.

**Review first**: Decisions D1 to D9, D16 and D17 to D25, "Known before measuring" under Fusion, then the slice table in Rollout.
**Not designed here**: question command or screen, API, Textract, deployment (Milestone 3); FAISS; a managed embeddings adapter.
**Precedence**: the specs `policy-questions` and `policy-evaluation` win wherever this design differs from them.
**Verified, not run**: every Milestone 1 symbol cited here was read in the code on 2026-12-29. Nothing was run and no package was installed. The `snowballstemmer` facts come from the exploration, and what the stemmer does with a given word comes from its published algorithm.
**Milestone 1 requirements**: none has to change. The receipt tables, the recordings and the ledger format stay as they are.
**Corrected on 2026-12-29** after the phase-contract validation: slice order (D1, `folded` and the fact matcher move to R1), explicit re-export (D8), damaged recording file (D9), tokenization (D16), fixed README statements and the trial-call count.

**Amended on 2026-12-29 (hybrid retrieval)**. R3 measured BM25 at hit@5 = 10 of 14 with nothing adjusted; three of the four misses share no word with their clause. The user then moved embeddings into the answer path. What changed:

- **Retrieval**: the answer path uses a hybrid of BM25 and a local embedding model (D17 to D24; sections "Embeddings ranking", "Fusion", "Committed vectors", "Local model", "Question without a committed vector", "Measurement"). This supersedes "BM25 only, embeddings as the optional slice R6" and the README rule that forbade "semantic" and "vector search".
- **Unchanged**: D1 to D16 (D2 only loses its reference to R6), the BM25 design with its term keys, the checks, the outcomes, the answer writer and the recording format. R3b changes no line of `bm25_retriever.py`.
- **Slices**: R6 no longer exists. R3b is new, after R3 and before R4b, in two stacked PRs (D25). R4b depends on R3b.
- **Consequences**: every frozen question now retrieves 5 passages, so the published run makes 20 calls, not 18. Updated for it: the note under the checks, Recordings, Evaluation commands, README statements, trial calls, `AGENTS.md`, Data Flow, File Changes, Interfaces, Testing, Rollout and Open Questions.
- **Fusion depth, corrected on 2026-12-29 before any measurement**: the first version of this amendment fused the complete rankings. The arithmetic showed that a clause sharing no word with the question could then never be sent when BM25 ranks 5 or more clauses. The user decided to fuse the first 5 positions of each ranking (D19, "Fusion", "Known before measuring"). The README discloses it.
- **Not verified**: the package (`fastembed` 0.10.0), the model id, its dimensions, license, input limit and download size come from section 2 of the exploration. Nothing was installed or run for this amendment; each is marked "to confirm in R3b on install". The symbols of R1 to R3 cited here were read on branch `feat/r3b-hybrid-retriever` on 2026-12-29.

## Technical Approach

Hexagonal, as in Milestone 1. `app/core` keeps using the standard library only; the boundary test (`tests/architecture/test_core_imports.py`) already covers the new modules. The stemmer, the prompt, the SDK call and the recordings live in `app/infrastructure`. The only driver is still the `eval` CLI, and `eval/wiring.py` is still the composition root.

Dependency direction: `eval` -> `app/infrastructure` -> `app/core`. `app/core` imports nothing from the other two.

The embedding package is imported in one place: a loader in `eval/wiring.py`, as the Anthropic SDK is. No module of `app/` imports it, and the evaluation, the tests and CI never load it: they read committed vectors.

## Architecture Decisions

| # | Decision | Choice | Rejected | Rationale |
|---|---|---|---|---|
| D1 | Shared evidence comparison (R1) | New `app/core/evidence.py` with `normalized_text`, `prints` and `NUMBER`, moved verbatim from `evidence_rule.py`, which now imports them | Importing the private names; a copy | One comparison for receipts and quotes. `test_evidence_rule.py` passes unmodified, which is the proof of no behavior change. It lands in R1 because `parse_policy` uses it |
| D2 | Where BM25 lives | `app/infrastructure/bm25_retriever.py`, behind `PassageRetriever` | BM25 in `app/core` | `snowballstemmer` is a third-party package, and retrieval is the replaceable part (D17) |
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
| D16 | Tokenization | Each token has a set of term keys: the stems of its written form, of its unaccented form and of that form without a final `s` or `es`. Two tokens are the same term when they share a key | Stem, then fold (the exploration's order); fold, then stem | The spec says accents and inflection must not prevent a match. See "Lexical ranking": the rejected orders cannot guarantee it |
| D17 | Retrieval in the answer path (amendment) | A hybrid behind `PassageRetriever`: the BM25 of R3, unchanged, and an embeddings ranking, fused by D19. Supersedes "BM25 only, embeddings as optional R6" | BM25 only; tuning BM25; embeddings only | BM25 measured 10 of 14, and three misses share no word with their clause, so no parameter recovers them. Embeddings alone would lose the exact matches of codes and figures, and BM25 already finds all 7 close-wording questions |
| D18 | Ports | `TextEmbedder` and `VectorIndex` in `app/core/ports.py`, one method each. No use case calls them: they are composed inside `DenseRetriever`. `PassageRanker` (a complete ranking) stays in infrastructure | No new port; a role argument (clause or question) on the embedder; both ports in infrastructure | A Bedrock embedder or a FAISS index is then one adapter and one wiring line, and the domain is not touched. `AGENTS.md` names both ports, and the project keeps every port in one core module. A role argument waits for the first model that needs it |
| D19 | Fusion | Reciprocal rank fusion of the first `PASSAGES_SENT` (5) positions of each ranking, fewer when a ranking has fewer. Constant 60, no weights, exact fractions, order by sum and then by clause number, first 5 sent. Constant, equal weight and depth were all fixed before any measurement of embeddings alone or of the hybrid, and nothing is tuned afterwards. The depth was decided by the user on 2026-12-29, from the arithmetic in the rationale and not from a result | Fusing the complete rankings (the first version of this amendment); a depth other than the passage count; a weighted or learned fusion; combining the scores; a similarity threshold | The BM25 ranking is partial: it holds only the clauses that share a term with the question, while the embeddings ranking holds every clause. Over complete rankings a clause in both gets at least 2/80, and a clause in the embeddings ranking alone at most 1/61. So whenever BM25 ranks 5 or more clauses, the hybrid could only re-order the candidates of BM25 and could never send a clause that shares no word with the question. That defeats the purpose of the hybrid: it is a defect of the rule, not a tuning choice. Fusing the top-k list of each retriever is also how reciprocal rank fusion is normally applied, and `PASSAGES_SENT` as the depth adds no constant. For the other rejections: 14 questions cannot calibrate a weight or a threshold, and BM25 scores and cosines are not on one scale |
| D20 | Vector comparison | `ExactCosineIndex`: exact cosine in the standard library, over about 20 vectors | FAISS; numpy | FAISS is a 17 to 20 MB wheel plus numpy to compare 20 vectors (exploration). Standard-library arithmetic adds no runtime dependency and gives the same order on every platform |
| D21 | Embedding model | A local multilingual model run through `fastembed` (ONNX), in the dependency group `embed`. Candidate: `paraphrase-multilingual-MiniLM-L12-v2`. **To confirm in R3b on install** | A hosted embeddings API (Voyage, Bedrock); `sentence-transformers` | No account, key or billable call, and AWS denied the Bedrock quota. `sentence-transformers` needs torch (exploration) |
| D22 | Vectors for CI | One committed file, `data/synthetic/policy/embeddings.jsonl`, served by `CommittedEmbedder`. Each vector is tied to its subject, the model id and the hash of the exact text | Running the model in CI; a key of clause number or question id alone; two files | CI would download about 220 MB from a third party on every run, and its floats could differ from those of the paid run. Without the text hash, an edited text would keep its old vector. One file has one model id, one command and one check |
| D23 | Missing vector or model | A typed error before any LLM call: `VectorMissing` in the evaluation, `EmbeddingModelUnavailable` outside it. Never BM25 alone, never a download | A silent fallback to BM25; a fourth outcome | A fallback changes the passages sent without notice and makes recordings stale. Nothing was learned about the policy, so it is an error, not an outcome |
| D24 | README wording | "recuperación híbrida (BM25 y embeddings locales)", with the name of the model. Supersedes the statement that forbade "semantic" and "vector search". Still never "vector database" or FAISS | Keeping "lexical retrieval" | The answer path now compares vectors. No index service exists, so none is named |
| D25 | Slice R3b | Two stacked PRs: R3b-1 (ports, both rankings, fusion, vector store; fakes only) and R3b-2 (model, vectors, wiring, measurement) | One PR | One PR forecasts about 415 lines, and R1 and R4a ended 50% and 33% over their forecasts. The split also puts the fusion in the history before any vector exists |

### Module layout

| Layer | Module | Slice | Holds |
|---|---|---|---|
| core | `app/core/evidence.py` | R1 | `normalized_text`, `prints`, `NUMBER` (D1) |
| core | `app/core/words.py` | R1 | Adds `folded(text) -> str`; `folded_words` is built on it, same behavior |
| core | `app/core/policy_document.py` | R1 | `Passage`, `PolicyMalformed`, `parse_policy(markdown)` |
| core | `app/core/policy_answer.py` | R2 | `DraftCitation`, `AnswerDraft`, `Citation`, `Answered`, `NotInPolicy`, `AnswerWithheld`, their enums and messages |
| core | `app/core/citation_check.py` | R2 | `review_draft`, `citation_problem`, `MIN_QUOTE_WORDS` |
| core | `app/core/answer_question.py` | R2 | `AnswerPolicyQuestion`, `PolicyAnswer`, `AnswerFailed` |
| core | `app/core/ports.py` | R2, R3b-1 | Adds `PassageRetriever`, `AnswerWriter`, `AnswerRejected` (R2); `TextEmbedder`, `VectorIndex` (R3b-1) |
| infrastructure | `bm25_retriever.py` | R3 | `Bm25Retriever`, `term_keys`, the stopword list |
| infrastructure | `dense_retriever.py` | R3b-1 | `ExactCosineIndex`, `DenseRetriever`, `clause_text`, `embedded_text` |
| infrastructure | `hybrid_retriever.py` | R3b-1 | `PassageRanker`, `RRF_CONSTANT`, `fused`, `HybridRetriever` |
| infrastructure | `embedding_vectors.py` | R3b-1 | `EmbeddedText`, `VectorStore`, `CommittedEmbedder`, `CommittedThenLocal`, `VectorMissing`, `text_sha256` |
| infrastructure | `local_embedder.py` | R3b-2 | `EmbeddingModel`, `LocalEmbedder`, `EmbeddingModelUnavailable` |
| infrastructure | `anthropic_call.py` | R4a | `MessagesClient`, `MessagesResource`, `CompletedCall`, `paid_call` |
| infrastructure | `jsonl_store.py` | R4a | `CallRecording`, `JsonlStore` |
| infrastructure | `answer_schema.py` | R4b | Prompt, version, Pydantic response models, `user_message`, `answer_prompt_sha256`, `parse_answer` |
| infrastructure | `anthropic_answer_writer.py` | R4b | `AnthropicAnswerWriter` |
| infrastructure | `replay_answer_writer.py` | R4b | `AnswerRecording`, `AnswerRecordingStore`, `RecordingAnswerWriter`, `ReplayAnswerWriter`, `message_sha256` |
| eval | `policy_facts.py` | R1 | `states(text, variants)`: the fact matcher (D13) |
| eval | `policy_questions.py` | R1 | Question models, loading and validation of both files, `QuestionFailed`, `EXAMPLE_HEADING` |
| eval | `policy_metrics.py` | R3, R3b-2, R5 | hit@5 (R3); position of the accepted clause in a ranking (R3b-2); answer metrics (R5) |
| eval | `policy_vectors.py` | R3b-2 | The subjects and their exact texts, `require_current_vectors`, `VectorFailed`, `write_vectors` |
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

Check 1 stays a contract of the use case, tested with a fake retriever. The hybrid returns 5 passages for any question, so no frozen question reaches it: the 6 questions without an expected answer depend on the null answer of check 3 and on the checks after it.

### Lexical ranking (`app/infrastructure/bm25_retriever.py`)

One of the two rankings of the hybrid, built in R3 and not changed by the amendment. `ranking(question)` returns every passage with a score above zero, best first; the hybrid takes its first 5. `retrieve` is BM25 alone, which only the evaluation uses.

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

### Embeddings ranking (`app/infrastructure/dense_retriever.py`, R3b-1)

| Topic | Design |
|---|---|
| Text of a clause | `clause_text(passage)`: heading, one space, text. It is the string that BM25 indexes. A question is embedded as it is written |
| Prefix | The candidate model is expected to need none; to confirm on install. If the confirmed model needs one per kind of text, it is a constant beside the model id |
| One function for the embedded text | `embedded_text(source)` in `dense_retriever.py` returns the exact string for a clause (`clause_text`) or a question, with any prefix. `DenseRetriever` and `eval/policy_vectors.py` both build the text only through it, so the hash always covers the same text that is embedded |
| Two embedders | `DenseRetriever(passages, clauses, questions, limit)`. `clauses.embed` is asked once per clause when the retriever is built; `questions.embed` once per question. They differ only outside the evaluation (see "Question without a committed vector") |
| Index | `ExactCosineIndex(vectors)`, the `VectorIndex` of this change. It refuses vectors of different lengths and a vector of zeros. `nearest(vector, limit)` returns ids with their similarity |
| Similarity | Dot product divided by both norms, with `math.fsum` over the products and `math.sqrt`. Stored vectors are not assumed to have length one |
| Order | Every clause, by `(-round(similarity, 9), number)`: the rounding rule of the BM25 scores, then the clause number |
| Used alone | `retrieve` returns the first `PASSAGES_SENT`. Only the evaluation uses it that way: hit@5 of embeddings alone comes from these 5 |
| In the hybrid | The same first 5 enter the fusion. The positions below them count only in the report of the misses |
| Deterministic | The same vectors give the same order on any machine: the committed decimals parse to the same floats, and product, `fsum`, square root and division are correctly rounded operations. The rounding to 9 decimals and the tie rule cover what is left. Not run: CI on Linux confirms it with the pinned test |

### Fusion (`app/infrastructure/hybrid_retriever.py`, R3b-1)

| Topic | Design |
|---|---|
| Inputs | The first `PASSAGES_SENT` (5) positions of the `ranking(question)` of each `PassageRanker`, fewer when the ranking has fewer. BM25 may give from none to 5 clauses. The embeddings ranking still computes the cosine of every clause, and only its first 5 enter the fusion. Positions start at 1 |
| Formula | For a clause `c`: the sum of `1 / (60 + position)` over the lists that hold `c` within those first 5. A list that does not hold it there adds nothing, whatever its position further down |
| Constants | `RRF_CONSTANT = 60`, in the module. The depth is the `limit` the retriever receives, which is `PASSAGES_SENT`: one number is both the depth of each list and the count sent. There is no weight parameter, so the weights are equal by construction |
| Arithmetic | `fractions.Fraction`. The sums are exact: no rounding, and nothing depends on the platform. A float appears only in reports |
| Order | By sum, highest first, then by clause number, lowest first. `retrieve` returns the first `PASSAGES_SENT`, or all when there are fewer. The use case then sends them in clause order (D6) |
| BM25 ranks nothing | The passages are the first 5 of the embeddings ranking, in its order |
| Deterministic | Completely, given the two rankings |
| Fixed before measuring | The constant 60, the equal weight and the depth 5. The first version of this amendment fused the complete rankings; the depth was corrected on 2026-12-29, before any vector existed (D19) |

Cases checked by hand, which are the unit tests of R3b-1 (lexical list, embeddings list, passages returned):

| Case | Lexical | Embeddings | Sums | Returned |
|---|---|---|---|---|
| A clause only in the embeddings list is sent, and the last lexical one is displaced | `[1, 2, 3, 4, 5]` | `[9, 1, 2, 3, 4]` | 1: 1/61 + 1/62; 2: 1/62 + 1/63; 3: 1/63 + 1/64; 4: 1/64 + 1/65; 9: 1/61; 5: 1/65 | `[1, 2, 3, 4, 9]` |
| A clause in both lists is ahead of both singles; a lexical list shorter than five; a tie | `[7, 3]` | `[8, 3, 10, 11, 12]` | 3: 2/62; 7 and 8: 1/61 each; 10: 1/63; 11: 1/64; 12: 1/65 | `[3, 7, 8, 10, 11]` |
| An empty lexical list | `[]` | `[4, 2, 9, 1, 6]` | 1/61 to 1/65 | `[4, 2, 9, 1, 6]` |
| A tie by clause number (spec scenario) | `[7, 3]` | `[3, 7]` | 1/61 + 1/62 each | `[3, 7]` |
| Position 6 adds nothing | `[1, 2, 3, 4, 5, 6]` | `[6, 7, 8, 9, 10]` | 1 and 6: 1/61; 2 and 7: 1/62; 3 and 8: 1/63 | `[1, 6, 2, 7, 3]` |

**Known before measuring** (what follows from the arithmetic; neither embeddings alone nor the hybrid has been measured, and no result is predicted):

- A clause in both first fives gets at least 2/65, about 0.0308. A clause in only one gets at most 1/61, about 0.0164. So every clause in both lists is ahead of every clause in one, and all of them are sent.
- The places left go to the clauses that are in one list only, by their position in it. The same position in the two lists is a tie, which goes to the lower clause number.
- With no clause in both lists, and at least 3 clauses in each, the passages are the first two of each list and the third of one of them, the one with the lower clause number.
- A clause first in one list alone is always sent when 3 or fewer clauses are in both lists. A clause second in one list alone is always sent when at most 1 is. This is how a clause that shares no word with the question can now be sent: by being near the top of the embeddings list.
- When both lists hold 5 clauses, a clause in position 4 or 5 of one list alone is sent only when enough of the positions above it, in both lists, are taken by clauses that are in both, and never when no clause is in both. A clause that BM25 alone found in position 4 or 5 can therefore be displaced.
- When BM25 ranks fewer than 5 clauses, the places it leaves go to the embeddings list.
- The passages always come from the union of the two first fives. The hybrid cannot find a clause that neither BM25 alone nor embeddings alone has in its first 5, and it can miss one that only one of them has.

### Committed vectors (`embedding_vectors.py`, R3b-1; `eval/policy_vectors.py`, R3b-2)

| Topic | Design |
|---|---|
| File | `data/synthetic/policy/embeddings.jsonl`. One file, one line per subject: 20 clauses, 20 frozen questions, 4 trial questions |
| Line | `model_id`, `subject`, `text_sha256`, `vector`. Subjects are `clause:<number>`, `question:<id>` and `trial:<id>` |
| Written | Components rounded to 6 decimals, keys sorted, lines sorted by subject, LF and a final newline, through `replace_text`. The same input gives the same bytes |
| Tied to | The model id, which pins a revision (see "Local model"), and `text_sha256`: the SHA-256 of the exact string given to the model, with the heading of a clause and any prefix |
| Replay | `CommittedEmbedder(store, model_id).embed(text)` looks for `(model_id, sha256(text))`. It holds no model, so it cannot compute. Without a vector it raises `VectorMissing`, which carries the hash only. Vectors of another model are never returned |
| Named check | `require_current_vectors(data_dir, store)` walks the clauses, the frozen questions and the trial questions. No line for a subject is `missing`; another hash or model is `stale`; a length other than `EMBEDDING_DIMENSIONS`, a vector of zeros or a component that is not finite is `malformed` (Pydantic reads `NaN` and `Infinity` as floats, and one of them makes the cosine order meaningless). It raises the shown error `VectorFailed`, which names the clause number or the question id |
| File that cannot be parsed | A line that is not valid JSON, or lacks a field, raises the Pydantic `ValidationError`, with its input hidden, when the store is built. The whole file fails and no id is named, as for the recording files |
| Where the check runs | In a test over the committed files (R3b-2), so CI has it at once. Before any call of `record --target policy` and `policy-trials` (R4b). First in `eval run` and `eval run --check`, which leave the README as it was (R5). `--check` ignores the trial recordings, not the trial vectors |
| What the hash proves | That the text is the one that was embedded. It does not prove that the numbers came from the model: a wrong or edited vector with the right hash passes every check that runs without the model. Only the `embed` test, outside CI, compares the file with the output of the model |
| Regeneration | `write_vectors`, run by `python -m eval embed`. A line is kept byte for byte only when it passes the named check for its subject: same model, same hash, and a vector that is not malformed. Every other subject is embedded again, so a malformed vector with a valid hash is repaired; a line that no subject needs is dropped. The command is the only writer of the file, and it reads texts only from the three committed files |
| Rebuilding a damaged file | A file that cannot be parsed stops `eval embed` too, with `error: ValidationError`, because the store reads it first. The file is deleted by hand and the command is run again: the store reads a missing file as empty, so every subject is embedded. This was chosen over a rebuild option of the command because it needs no code |

### Local model (`app/infrastructure/local_embedder.py`, R3b-2)

| Topic | Design |
|---|---|
| Package and group | `fastembed`, in a new group `embed` of `pyproject.toml`, outside `default-groups`. `uv sync --locked` and CI do not install it; `uv.lock` changes. It is not added to `live`: that group is for billable calls, and a paid run reads committed vectors and does not need the model |
| Import | Only inside the loader of `eval/wiring.py`, as `anthropic_client()` imports its SDK. `LocalEmbedder(load)` takes a function that returns an `EmbeddingModel`, a protocol of its module, so it is tested with a stub |
| mypy | `fastembed.*` joins the override list (`ignore_missing_imports`), because CI does not install it. The adapter converts every component with `float()`, so no `Any` leaves it |
| Core boundary | `TextEmbedder` and `VectorIndex` use only `collections.abc` and `typing`. `tests/architecture/test_core_imports.py` needs no change |
| Model id | `EMBEDDING_MODEL_ID` and `EMBEDDING_DIMENSIONS` in `app/settings.py`. The id must pin exact weights, so new weights under the same name do not go unnoticed: the revision of the model repository when the package accepts one; otherwise the SHA-256 of the weights file, checked by `eval embed`; at the least, the locked package version. **To confirm on install** |
| Output | Python floats rounded to 6 decimals: a live vector and a committed one are the same kind of value |
| Load | On the first `embed`, from local files only. Answering never downloads |
| Failure | Package not installed, files absent, or a run that fails: `EmbeddingModelUnavailable`, raised unchained and with no text of the question |
| Input limit | The exploration reports 128 tokens for the candidate; the longest clause has 48 words plus its heading. `eval embed` must refuse a text over the limit and name its subject. How the token count is read is confirmed on install |
| Command | `uv run --isolated --locked --group embed python -m eval embed`. No approval is involved: no account, key or billable call. It is the explicit step that gets the model, and the only one that may download it (about 220 MB, to confirm) |
| Privacy | A live vector is returned and dropped. No cache, no log line and no file holds it |

**Milestone 3, as a consequence and not as work of this change**: the Lambda image must hold the `embed` group and the model files, fetched when the image is built, and it will be larger and slower to start. The alternative is a managed `TextEmbedder`: the clause vectors are then made again with that model, retrieval is measured again, and every recording whose passages change needs a new paid run.

### Question without a committed vector (D23)

| Where | Design |
|---|---|
| Evaluation, tests, CI, paid runs | `CommittedEmbedder` for clauses and questions. A missing vector is `VectorMissing`; nothing is computed or replaced |
| Outside the evaluation | `CommittedThenLocal(committed, local)`, for the question only: the committed vector when the exact text has one, otherwise `local.embed`. Clause vectors always come from the committed file |
| Model not available | `EmbeddingModelUnavailable` leaves `retrieve`, so the writer is never called. The use case logs the question hash and the type name, and raises `AnswerFailed`. `AnswerFailed` keeps only the type name, and that name is the cause |
| Never | BM25 alone as a fallback; a download; a fourth outcome |
| Driver | None in this change. `answering_retriever(data_dir)` in `eval/wiring.py` builds this path, tested with a fake model and with a loader that fails. Milestone 3 calls it |

### Measurement (R3b-2)

| Step | Rule |
|---|---|
| 1 | R3b-1 is committed first: constant 60, no weights, the first 5 of each ranking, ties, 5 passages. A test pins 60 and 5 |
| 2 | The model is confirmed on install (id with its revision, license, dimensions, input limit) and written in `app/settings.py`. If it cannot be used, stop and report before anything is measured |
| 3 | `eval embed` writes the vectors. They are committed |
| 4 | One measurement over the 14 answerable questions: BM25 alone (still 10), embeddings alone, the hybrid |
| 5 | `tests/integration/test_policy_retrieval.py` keeps `RETRIEVED` and `Share(10, 14)` for BM25, and adds the passages of the hybrid for the 20 questions, its measured count and the count of embeddings alone |
| 6 | Every question that any of the three misses is reported with the position of its accepted clause in the complete BM25 ranking, in the complete embeddings ranking and in the fused order (`accepted_rank`), in the PR body and in `apply-progress.md` |
| 7 | Nothing is changed afterwards. The user decides whether the result is enough to pay; no paid run starts before that |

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
| Missing or stale | Found later, per receipt or question, and reported with its id. Key miss: the question, any passage sent, their order or count, the template, the prompt version or the model changed. A change of tokenization, of the fusion, of the embedding model or of the committed vectors acts through the passages, and only when it changes the 5 that are sent. Or `prompt_sha256` differs: the prompt, schema or effort was edited without a new version. Replay raises `RecordingMissing` and never calls |
| Not part of the key | The embedding model id and the vectors. Vectors made again that leave the message unchanged keep the recording valid |
| Not stale | A clause that is not sent for that question; expected facts; the checks. These change the table, so `--check` reports a stale block |
| No recording needed | A question for which the retriever returns nothing. With the hybrid no frozen question is one: the published file holds 20 recordings |

### Paid-call matching (`eval/publish.py`)

`_require_paid_calls` takes the receipt recordings and the question recordings together. It builds one `Counter` of `(model_id, input_tokens, output_tokens)` over the settled ledger calls and makes one loop: receipts in corpus order, then questions in file order. Each recording consumes one call. The first one without a call raises its own shown error: `DocumentFailed` or `QuestionFailed`, with `RecordingNotPaid`. Trial recordings are not in the pass, and leftover ledger calls are not an error.

### Evaluation commands

| Command | Effect |
|---|---|
| `python -m eval record --live` | Unchanged: `--target receipts` is the default |
| `python -m eval record --live --target policy-trials` | Paid calls for `trial-questions.json`, recorded in `policy-trials.jsonl` |
| `python -m eval record --live --target policy` | Paid calls for `questions.json`, recorded in `policy-answers.jsonl`. A question with a valid recording is not called again; the first failed call stops the run. Every frozen question retrieves passages, so a complete run makes 20 calls |
| `python -m eval embed` | Runs the local model (group `embed`, no approval) and writes `embeddings.jsonl` for the clauses and both question files. It prints how many vectors were embedded and how many were kept (R3b-2) |
| `python -m eval run` | Checks the vectors, replays receipts and questions with the committed vectors, matches the paid calls in one pass, and writes `receipt tables + policy section` between the markers |
| `python -m eval run --check` | Writes nothing. Fails on a stale block; on a missing, stale or unpaid recording, naming the receipt or question id; on a missing, stale or malformed vector, naming the clause or the question, trial questions included; on a recording or vector file with a line that cannot be parsed, naming no id; and on an unused recording in `extraction.jsonl` or `policy-answers.jsonl`. The trial recordings are not read |

Approval is the existing `approve`: `--live` and `NOMINA_ALLOW_SPEND=1`. Both question files are validated before any call (see "R1 acceptance"), and so are the vectors (`require_current_vectors`). A paid run uses the committed vectors, so it sends the passages that CI will replay, and it does not need the `embed` group.

Metrics are the ones of `policy-evaluation`, each a `Share` shown as "N de M". `_cost` and `_latency` of `eval/metrics.py` become public and are reused. Cost and latency cover the calls made.

### README statements (R5, in Spanish, next to the policy results)

| Statement | Source |
|---|---|
| Model, prompt version, recording date, number of questions, clauses and calls | Generated header line of the section |
| The answers use hybrid retrieval (BM25 and local embeddings), with the name of the embedding model and the passage count (D24) | Generated header line (`EMBEDDING_MODEL_ID`, `PASSAGES_SENT`), and fixed text |
| hit@5 of BM25 alone, of embeddings alone and of the hybrid | Three generated rows, computed in every run from the committed vectors |
| BM25 alone was measured first, at 10 of 14. The method was changed because of that result on the published questions | Fixed text. A test compares its "10 de 14" with the generated BM25 row |
| The fusion was fixed before the hybrid was measured: constant 60, equal weights, and the first 5 positions of each ranking | Fixed text. A test compares its 60 and its 5 with `RRF_CONSTANT` and `PASSAGES_SENT` |
| The depth was changed from the complete rankings to the first 5 of each before any measurement of embeddings or of the hybrid. Reason: BM25 ranks only the clauses that share a word, so over complete rankings a clause without a shared word could never be sent when BM25 ranked 5 or more. It was a correction of the design, decided from the arithmetic and not from a result | Fixed text |
| The vectors are committed and the evaluation does not run the model. All 20 questions reach the LLM, so a question without an answer depends on the LLM returning none and on the checks | Fixed text |
| A policy of this size would fit in the prompt, so the retrieval is there to demonstrate the method | Fixed text |
| The policy is fictitious | Fixed text |
| The same author wrote the policy, the questions and the prompt | Fixed text |
| Number of trial calls | Fixed text; the number is checked by a test against the ledger (below) |
| Number of published paid runs | Fixed text. No file records a run, so no test can check it |
| Nothing was tuned after either measurement, BM25 alone or the hybrid; or every adjustment of the retriever, the fusion, the embedding model or the passage count that was made, and that the published questions were used for it | Fixed text |
| A real quote may not support its answer; the evaluation detects it only through the required facts and accepted clauses: a false statement next to the right facts is not detected; numbers written in words are not checked | Fixed text |

**Trial-call count.** A call that ends without a response is in the ledger and in no recording file, so the trial file cannot give the count. The count comes from the ledger:

- The ledger at `v0.1.0` has 33 calls, 31 settled and 2 never settled; the last is at `2026-12-30T00:13:29.835260Z` (read in the committed file on 2026-12-29). `SpendGuard.reserve` only appends.
- Milestone 2 calls are the ledger calls after those 33, settled or not.
- Trial calls = Milestone 2 calls minus the recordings of `policy-answers.jsonl`. They are every Milestone 2 call that did not produce a published recording: prompt trials, calls that ended without a response, and calls whose recording was replaced. The README says so in these words.
- The test (R5) pins the count 33 and the time of call 33, checks that every later call is later, and compares the number in the fixed phrase with that difference.
- With the hybrid every trial question retrieves passages, so each of the 4 makes a call. The embedding model is not in the ledger: `eval embed` adds no call and changes no count.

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

`VectorMissing` and `EmbeddingModelUnavailable` take that same path: the log has the question hash and the type name. `VectorMissing` carries a text hash, `VectorFailed` a clause number or a question id. No vector is ever logged.

### `AGENTS.md` and `openspec/config.yaml` (R5)

| Place | Change |
|---|---|
| The one idea, Flow step 6 | Three outcomes: answer with the cited clause, "not in the policy", or withheld because the document could not back it |
| Architecture table | Remove "Vector index: FAISS file stored in S3". Add "Retrieval, Milestone 2: hybrid of BM25 (in the project, Spanish stemming) and a local embedding model, exact cosine in memory, reciprocal rank fusion, vectors committed". The LLM row says the Anthropic API also answers the policy questions. The Bedrock row keeps embeddings only as a possible adapter behind `TextEmbedder`, not built |
| Ports sentence | Document reader, field extractor, passage retriever, answer writer, text embedder, vector index and audit log; file storage in Milestone 3 |
| Layout, Evaluation, Milestones | No `faiss` adapter; 20 questions, 6 without an answer, hit@5 for three retrievers; Milestone 2 is "hybrid retrieval with citations". Milestone 3 gets a note: its image needs the embedding runtime and the model |
| Commands | The `eval run` rows say that both evaluations are replayed and the vectors checked. A new row for `eval embed`, written once it has been run |
| `config.yaml` context | State line updated; "FAISS on S3" removed from the planned cloud; local embeddings and the `embed` group named |

## Data Flow

    question --PassageRetriever (HybridRetriever)--> 5 passages, best first
        |   BM25 ranking (clauses with a shared term) --+
        |                                               +--> first 5 of each; sum of 1 / (60 + position); ties by clause number
        |   embeddings ranking (every clause) ----------+
        |        clause vectors:  committed file
        |        question vector: committed file by text hash; outside the evaluation, else the local model
        | VectorMissing or EmbeddingModelUnavailable --> AnswerFailed; the writer is not called
        | none (a retriever other than the hybrid) --> NotInPolicy(nothing_retrieved); the writer is not called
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
| `app/core/ports.py`, `tests/fakes.py` | R3b-1 | Modify: `TextEmbedder`, `VectorIndex`; a fake embedder |
| `app/infrastructure/dense_retriever.py`, `hybrid_retriever.py`, `embedding_vectors.py` | R3b-1 | Create: embeddings ranking and exact cosine; fusion; vector store and the two embedders that read it |
| `app/infrastructure/local_embedder.py`, `eval/policy_vectors.py` | R3b-2 | Create: adapter of the local model; the named vector check and the regeneration |
| `eval/wiring.py`, `eval/policy_metrics.py`, `eval/__main__.py`, `app/settings.py` | R3b-2 | Modify: the three retrievers, the answering retriever and the model loader; `accepted_rank`; the `embed` command and `VectorFailed` among the shown errors; `EMBEDDING_MODEL_ID`, `EMBEDDING_DIMENSIONS` |
| `pyproject.toml`, `uv.lock` | R3b-2 | Modify: group `embed`; marker `embed`, deselected in `addopts`; `fastembed.*` in the mypy override list |
| `data/synthetic/policy/embeddings.jsonl` | R3b-2 | Create, by `eval embed` |
| `tests/integration/test_policy_retrieval.py`, `tests/contract/test_passage_retriever_contract.py` | R3b-1, R3b-2 | Modify: embeddings and hybrid join the contract suite (R3b-1); the hybrid pins beside the BM25 ones (R3b-2) |
| `app/infrastructure/bm25_retriever.py` | R3b | Not modified |
| `app/infrastructure/jsonl_store.py`, `anthropic_call.py` | R4a | Create (D8, D9) |
| `app/infrastructure/replay_extractor.py`, `anthropic_extractor.py` | R4a | Modify: use the shared pieces; explicit re-export of `MessagesClient` |
| `app/infrastructure/answer_schema.py`, `anthropic_answer_writer.py`, `replay_answer_writer.py`, `eval/record_policy.py` | R4b | Create |
| `eval/wiring.py`, `eval/__main__.py`, `app/settings.py` | R4b | Modify: answer writers and stores; `--target` and `QuestionFailed` among the shown errors; `ANSWER_MODEL_IDS`, shared-budget comment. `eval/record_policy.py` checks the vectors before any call |
| `data/synthetic/recordings/policy-trials.jsonl`, `policy-answers.jsonl`, `spend-ledger.json` | R4b | Create and modify, by the approved runs |
| `eval/policy_runner.py`, `eval/policy_table.py` | R5 | Create |
| `eval/policy_metrics.py`, `eval/publish.py`, `eval/metrics.py`, `eval/__main__.py` | R5 | Modify: answer metrics and the three hit@5 rows; the vector check first, both evaluations and the single pass; public cost and latency; run message |
| `README.md`, `AGENTS.md`, `openspec/config.yaml`, `tests/unit/evaluation/test_table.py` | R5 | Modify: policy results and the fixed statements; the updates above; the `data` fixture also copies `policy/`, vectors included |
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

Added by the amendment (R3b):

```python
class TextEmbedder(Protocol):                         # app/core/ports.py
    def embed(self, text: str) -> Sequence[float]: ...   # the exact text; the adapter adds nothing

class VectorIndex(Protocol):                          # app/core/ports.py
    def nearest(self, vector: Sequence[float], limit: int) -> Sequence[tuple[str, float]]: ...
                                                      # ids with their similarity, closest first

class PassageRanker(Protocol):                        # hybrid_retriever.py; Bm25Retriever already fits
    def ranking(self, question: str) -> Sequence[tuple[Passage, float]]: ...   # complete, best first

class DenseRetriever:                                 # a PassageRetriever and a PassageRanker
    def __init__(self, passages: Sequence[Passage], clauses: TextEmbedder, questions: TextEmbedder,
                 limit: int,
                 index_of: Callable[[Mapping[str, Sequence[float]]], VectorIndex] = ExactCosineIndex,
                 ) -> None: ...

def fused(rankings: Sequence[Sequence[Passage]], depth: int) -> list[tuple[Passage, Fraction]]: ...
                                                      # only the first `depth` of each ranking count

class HybridRetriever:                                # a PassageRetriever and a PassageRanker
    def __init__(self, rankers: Sequence[PassageRanker], limit: int) -> None: ...
                                                      # `limit` is the depth of each list and the count sent
    def ranking(self, question: str) -> list[tuple[Passage, float]]: ...
                                                      # ordered by the exact fractions of `fused`; each sum
                                                      # becomes a float only after ordering, as the score returned

def embedded_text(source: Passage | str) -> str: ...  # dense_retriever.py; the exact string that is hashed and embedded

class VectorStore:                                    # embedding_vectors.py
    def __init__(self, path: Path) -> None: ...       # validates every line; a bad one raises
    def of_subject(self, subject: str) -> EmbeddedText | None: ...
    def find(self, model_id: str, text_sha256: str) -> EmbeddedText | None: ...
    def replace_all(self, vectors: Iterable[EmbeddedText]) -> None: ...

class CommittedEmbedder:                              # raises VectorMissing; holds no model
    def __init__(self, store: VectorStore, model_id: str) -> None: ...
class CommittedThenLocal:                             # stores nothing
    def __init__(self, committed: CommittedEmbedder, local: TextEmbedder) -> None: ...
class LocalEmbedder:                                  # raises EmbeddingModelUnavailable
    def __init__(self, load: Callable[[], EmbeddingModel]) -> None: ...

def require_current_vectors(data_dir: Path, store: VectorStore) -> None: ...   # raises VectorFailed
def write_vectors(data_dir: Path, store: VectorStore, embedder: TextEmbedder) -> tuple[int, int]: ...
def accepted_rank(question: PolicyQuestion, ranking: Sequence[Passage]) -> int | None: ...

# eval/wiring.py
def policy_retrievers(data_dir: Path) -> PolicyRetrievers: ...   # bm25, embeddings, hybrid; committed vectors only
def policy_retriever(data_dir: Path) -> HybridRetriever: ...     # the hybrid of the line above: the answer path
def answering_retriever(data_dir: Path) -> HybridRetriever: ...  # a question without a vector goes to the local model
```

All three retrievers are `PassageRetriever`s, so the use case takes any of them. The method of `EmbeddingModel` is the one that the package offers; it is written when the package is installed.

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
| Unit, test first | Fusion (R3b-1) | The five cases checked by hand in "Fusion", with their exact sums: a clause only in the embeddings first five that is sent; a clause in both lists ahead of both singles; a lexical list shorter than five; an empty lexical list, which gives the embeddings order; a tie resolved by clause number; position 6 of a ranking adding nothing. Also the scenarios of "Hybrid retrieval" as the spec states them; a document of fewer than 5 clauses returns all; `RRF_CONSTANT == 60`; the sums are exact fractions |
| Unit, test first | Cosine and embeddings ranking (R3b-1) | (3, 4) and (4, 3) give 0.96; (1, 0) and (0, 1) give 0; (1, 0) and (2, 0) give 1, so length does not count; equal similarity in clause order; a vector of zeros and unequal lengths are refused; each question is embedded once |
| Unit | Vector store and its embedders (R3b-1) | Round trip to the same bytes; lookup by model and hash; another model or text raises `VectorMissing` with a hash only; a damaged line raises `ValidationError` without its values; `CommittedThenLocal` calls the fake model only when no vector is committed, and writes nothing |
| Unit | Local embedder and the missing model (R3b-2) | Stub model: floats rounded to 6 decimals. A loader that raises `ImportError` and a run that raises both give `EmbeddingModelUnavailable`. Through the use case: `AnswerFailed` with that type name, the fake writer not called, no passage from BM25 alone |
| Unit | Vector check (R3b-2) | On a copy of the data: an edited clause 9 is named as stale; a frozen or a trial question without a line is named as missing; another model id is stale; a short vector is malformed. `write_vectors` keeps valid lines byte for byte and drops the unused ones |
| Unit | `embed` command (R3b-2) | With a fake embedder: writes the file and reports the counts. With a loader that fails: `error: EmbeddingModelUnavailable`, and the file is as it was |
| Unit | Metrics, section, publish (R5) | Spec scenarios: the four outcomes add up to 20; 20 calls when every question made one, 19 with a retriever that returns nothing for one; three hit@5 rows, BM25 at 10 of 14; one ledger call for a receipt and a question; an unused policy recording; a trial file is ignored; a damaged `policy-answers.jsonl` gives `error: ValidationError` and leaves the README as it was. A bad vector of a clause, a frozen question and a trial question each fails `run` and `run --check` by name and leaves the README as it was; a vector file that cannot be parsed gives `error: ValidationError` |
| Unit | README (R5) | The trial-call number of the fixed phrase equals the ledger difference; the count and time of the Milestone 1 calls are pinned |
| Unit | `record --target` | No approval stops before any call; a recorded question is not called again; a trial writes only the trial file; a provider without a writer stops; a bad vector stops before any call |
| Redaction | Logs and CLI errors | A question holding the canary RFC `ZUQX850230AB4`; `caplog` and stderr hold the hash or question id and the exception type only. The same question without a vector, and without a model: only the hash and `VectorMissing` or `EmbeddingModelUnavailable`, and no vector |
| Contract | `AnswerWriter` | One suite: fake, replay, Anthropic with a stub, real Anthropic (`live`, skipped without the approval); Bedrock stub from R7. Complete meta on both results; no network |
| Contract | `PassageRetriever` | Fake, BM25, embeddings and hybrid, the last two over a fake embedder (R3b-1): at most the limit, only passages of the document, no repeats, the same result twice, no network |
| Contract | `TextEmbedder` | Fake, committed, and local with a stub; the real model under the `embed` marker. One length, finite numbers, the same vector for the same text; no network outside `embed` |
| Integration | Policy against code and the clauses of "R1 acceptance"; hit@5 pinned to the measured count; `run` and `run --check` over the committed recordings | Committed files, copied to a temporary directory |
| Integration | Committed vectors and the hybrid (R3b-2) | `require_current_vectors` passes on the committed files. BM25 keeps its pinned passages and `Share(10, 14)`. The passages of the hybrid for the 20 questions, its measured count and the count of embeddings alone are pinned, with `PASSAGES_SENT == 5` and the model id of the file equal to the configured one. Sockets are refused |
| Marked `embed` | The real model | A new marker, deselected in `addopts` beside `live` and `ocr`, with `pytest.importorskip("fastembed")`. The committed vectors against the output of the model, within a tolerance; the pinned passages of the hybrid with the model. Run with `uv run --isolated --locked --group embed pytest -m embed --no-cov`. Never in CI |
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
| R3b-1 | `TextEmbedder` and `VectorIndex`, embeddings ranking with exact cosine, fusion, vector store and its two embedders. Fakes only: no package, no vector, nothing measured. Branch `feat/r3b-hybrid-retriever`, stacked on `feat/r3-bm25-retriever` | ~225 | R1; R2; R3 |
| R3b-2 | Local model adapter, group `embed`, `eval embed`, committed vectors, named vector check, wiring of the hybrid, the one measurement and its pins. Branch `feat/r3b-embedding-vectors`, stacked on R3b-1 | ~190 | R3b-1; R1; R3 |
| R4a | Generic store and shared paid call. No new behavior | ~175 | None |
| R4b | Prompt and schema, Anthropic writer, answer recordings, `record --target`. **Ends with the two approved paid runs** | ~345 | R1, R2, R3, R3b, R4a |
| R5 | Answer metrics with three hit@5 rows, README section and statements, vector check and single-pass paid matching in `run` and `--check`, `AGENTS.md` and `config.yaml` | ~325 | R4b with recordings; R3b-2 |
| **CUT LINE** | **R1 to R5, with R3b: minimum presentable, released as v0.2.0** | **~1,890** | |
| R7 | Bedrock answer writer with a stub. Optional, after the cut line | ~90 | R4b |

- **Order checked again for the amendment, by the functions each module uses**: R1 uses only Milestone 1 code. R2 uses `Passage` and the evidence module of R1. R3 uses `Passage`, `folded` and the question files of R1, and the `PassageRetriever` port of R2. R3b-1 uses `Passage` (R1), `app/core/ports.py` and `tests/fakes.py` (R2), `Bm25Retriever.ranking` and the contract suite (R3), and `replace_text` of Milestone 1; it imports no `eval` module. R3b-2 uses the modules of R3b-1, `load_policy`, `load_questions` and `load_trial_questions` (R1), and `clause_retrieved`, the wiring and the integration test of R3. Inside `eval`, `policy_vectors.py` and `wiring.py` both import `policy_questions.py` and neither imports the other. R4a uses only Milestone 1 code, and R3b uses nothing of R4a. R4b uses the question files, the use case, the hybrid retriever and vector check of R3b-2, and the store. R5 uses the fact matcher of R1, `citation_problem` of R2, hit@5 of R3, the three retrievers and the vector check of R3b-2, `CallRecording` of R4a and the recordings of R4b. No slice uses a later one.
- **Why R3b is two PRs (D25)**: counted together they forecast about 415 lines, over the limit before any overrun. R3b-1 has no dependency, no data and no measurement, so it can be reviewed while the package is installed. R3b-2 holds everything that depends on the model.
- **R3b-2, in order**: tell the user before the first install and download; confirm the model on install; `eval embed`; commit the vectors; measure once; pin; report. See "Measurement".
- **R1 is not split**: with the evidence module, `folded` and the fact matcher it forecasts about 220 lines (55, 5 and 25 more than before), under the limit.
- **Why R4 is split**: counted with the deletions of the refactor and the record command, it forecasts about 515 lines. R4a touches only Milestone 1 code, is proven by the unchanged receipt table, and is the part to revert if a Milestone 1 result changes. It writes no prompt, so it can merge before R1 without breaking the freeze order.
- **If R4b passes 400**: `eval/record_policy.py` and the `--target` option move to their own PR, before the paid runs.
- **Paid runs, inside R4b**: 1. code and tests green with stubs. 2. Approved trial run (`--target policy-trials`); a prompt adjustment gets a new version. 3. The prompt is committed: policy, questions, BM25, the fusion, the embedding model id, the committed vectors, the passage count and the prompt are now frozen. 4. Approved published run (`--target policy`), 20 calls. 5. Both recording files and the ledger are committed in the same PR.
- **Ask for the decision when R3b-2 reports**: the three hit@5 counts are known then. The user decides whether the hybrid is enough to pay; that decision is not the approval of a run. R5 cannot publish without recordings.
- **Schedule**: R3b adds two PRs and one install to a milestone due on 2026-12-30.
- **Between R4b and R5** the Milestone 1 `run --check` still passes: it reads only `extraction.jsonl`, and extra ledger calls are not an error.
- **Release**: `release/0.2.0` into `main`, tag `v0.2.0`, version in `pyproject.toml`, merge back to `develop`.
- **Rollback**: revert slice PRs newest first. A bad recording is restored together with the block of the README; the ledger is kept.

## Open Questions

**For the user**

- [ ] **Policy figures** (tenure, amounts, terms, rate): approve in the R1 PR, before the freeze.
- [ ] **Paid runs**: two approvals at the time of each run, trial (4 calls) and published (20 calls: every question now retrieves passages), same ledger and USD 5 limit. Worst case reserved per call is about USD 0.009, so about USD 0.04 and USD 0.18.
- [ ] **hit@5 needed to pay**: no minimum is fixed. The user decides after the three counts are reported, and no paid run starts before that. The earlier recommendation of at least 12 of 14 is withdrawn with the method it was written for.
- [ ] **Install and download**: R3b-2 installs `fastembed` with its dependencies and downloads a model of about 220 MB from a public repository. No account or cost, but the user is told first.

**Technical, settled in their slice**

- [ ] `snowballstemmer`: confirm the locked version and whether it ships type information; otherwise add it to the mypy override list (R3).
- [ ] Term keys: what the stemmer returns for a given word was not run. The two guarantees of D16 do not depend on it; the verb forms do, and hit@5 measures them before the freeze (R3).
- [ ] `MIN_QUOTE_WORDS = 4` and `effort: "low"`: observed on the trial calls. A change of effort is a prompt change before the freeze. A change of the minimum after the run needs no new recording, but the block becomes stale.
- [ ] Headings of the clauses that the tests and `EXAMPLE_HEADING` name: fixed when the policy text is approved (R1).
- [ ] BM25 on Windows and Linux: confirmed only when CI replays the recordings (R4b). A difference would show as `RecordingMissing`.
- [ ] Trial-call count: it assumes that no receipt is recorded again after `v0.1.0`. A later receipt run (scans, Milestone 1 slice S9) would need a purpose on each ledger call, which changes the ledger format.
- [ ] Spec point this design adds to: passages are sent in clause order (the spec fixes only the retrieval order).
- [ ] `RecordingMissing` words its message with "document" also for a question; the CLI shows only its type and the question id.

**Embeddings, settled in R3b-2 on install (nothing below is verified)**

- [ ] The model: its exact id, that the locked `fastembed` offers it, its license, its dimensions (`EMBEDDING_DIMENSIONS`) and whether it needs a prefix. If it cannot be used, stop before measuring: choosing another model after a measurement is an adjustment.
- [ ] Pinning the weights: whether the package accepts a revision; otherwise how the weights file is found to hash it.
- [ ] Loading from local files only: the parameter or setting that forbids a download while answering, and where the files are kept.
- [ ] Input limit: how the token count of a text is read, and the count of the longest clause. If it cannot be read, report it before measuring.
- [ ] `uv lock` with `onnxruntime` for every platform of the lock, and whether `fastembed` ships type information.
- [ ] Float parity. Replay reads committed decimals, so Windows and Linux are expected to give the same order; CI confirms it with the pinned test. The model itself may give other last decimals on another platform: vectors are made on one machine, and the `embed` test compares within a tolerance, fixed on its first run.
- [x] Fusion depth: closed. The requirement "Hybrid retrieval" states the first 5 positions of each ranking, which matches D19.
- [ ] Points this design adds to the spec: the file format and the subject names; the rounding of the cosine to 9 decimals and of the components to 6; `answering_retriever` exists without a command that calls it.
