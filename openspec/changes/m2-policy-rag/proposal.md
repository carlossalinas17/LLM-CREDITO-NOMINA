# Proposal: Policy Questions with Citations (Milestone 2)

## Intent

Answer credit policy questions from the document only, with code-checked citations and measured results. Serves AGENTS.md Milestone 2, **due 2026-12-30**.

## Scope

### In Scope
- R1 fictitious policy, 20 questions, clause parser
- R2 citation checks, outcomes, ports, use case
- R3 BM25 retriever
- R4 prompt, Anthropic adapter, recordings, paid run
- R5 metrics, README, `AGENTS.md`; release v0.2.0

**Cut**: R1–R5 is the minimum. Then, if time allows, R6 (local embeddings, compared with BM25) and R7 (Bedrock adapter with a stub); drop R7 first. Without R5, v0.1.0 stays presentable.

### Out of Scope
- FAISS, LLM judge, question command or screen
- M3; AGENTS.md exclusions

## Capabilities

### New Capabilities
- `policy-questions`: policy document, retrieval, citations, outcomes, recorded and capped calls
- `policy-evaluation`: question set, metrics, README section

### Modified Capabilities
None: Milestone 1 is not archived, so `openspec/specs/` is empty.

## Approach

The user confirmed retrieval and outcomes; the rest follows the exploration.

| Topic | Decision |
|---|---|
| Retrieval | Own BM25 with `snowballstemmer`, behind `PassageRetriever`; README says "lexical retrieval (BM25)", never semantic or vector search |
| Outcomes | `Answered`, `NotInPolicy`, or withheld with its own message: the document could not back the answer |
| Citations | Every quote must be in a passage sent, and every number of the answer in a quote |
| Evaluation | Policy, questions, retriever and prompt frozen before the paid run |
| Delivery | One PR per slice into `develop`, ≤400 production lines |

**Milestone 1 code**: the recording store becomes generic, and one pass matches receipts and questions to paid calls. If a Milestone 1 requirement must change, stop and ask.

**Open, for the user**
- Policy figures (tenure, amounts, terms, rate): approve before the freeze.
- Paid run (Anthropic API): about 20 calls plus 3 or 4 trials, same ledger, USD 5 total. Milestone 1's approval does not cover it.

## Affected Areas

| Area | Impact |
|---|---|
| `app/core/`, `app/infrastructure/`, `eval/`, `tests/` | New, Modified |
| `data/synthetic/policy/` | New |
| `app/settings.py`, `pyproject.toml`, `uv.lock`, `README.md` | Modified |
| `AGENTS.md`, `openspec/config.yaml` | Modified: architecture table, ports, outcomes, no FAISS |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Late approval blocks R5 | Med | Ask when R3 merges |
| BM25 misses paraphrases | Med | Measure hit@5 before paying |
| Tuning on published questions | Med | Separate trial questions; README discloses adjustments |
| Real quote, wrong answer | Med | Code cannot detect it; the table counts it |
| Refactor breaks Milestone 1 | Low | Its table must not change |

## Rollback Plan

- Revert slice PRs on `develop`, newest first; `main` changes only through releases.
- Revert R4 if Milestone 1 results change.
- Bad recording: restore recording and table together; keep the ledger.

## Dependencies

- User approvals and merges
- Anthropic API credit

## Success Criteria

- [ ] CI passes without credentials
- [ ] Every answer shown has a verified citation
- [ ] A test ties the policy to `CAPACITY_POLICY`
- [ ] Table shows hit@5, correct answers, not answered, **wrong and shown**, cost and latency
- [ ] Milestone 1 recordings and results unchanged
- [ ] Total spend ≤ USD 5
