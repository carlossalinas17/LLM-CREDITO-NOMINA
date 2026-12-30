# Policy Questions Specification

> **Amended on 2026-12-29.** BM25 alone retrieved an accepted clause for 10 of the 14 answerable questions, and three of the misses share no word with their clause. The answer path now uses a hybrid of BM25 and local embeddings (slice R3b), with committed vectors. The citation checks, outcomes, spending and trial rules did not change.

## Purpose

An analyst asks about the credit policy and gets an answer with verified citations, or a clear statement that there is none to show. The LLM writes; code retrieves, checks the citations and decides what is shown.

**Cut line**: R1 to R5, including R3b (local embeddings and the hybrid retriever). The Bedrock answer writer (R7) is optional and adds no requirement here.

## Requirements

### Requirement: Fictitious policy document

**Slice**: R1

The policy MUST be one document in Spanish that states that it is fictitious and that the capacity calculation does not approve a loan. It MUST NOT name a real lender, law or contact. Its invented figures MUST be approved by the user before the freeze defined in `policy-evaluation`.

The document MUST be divided into numbered clauses of at most 80 words. Each clause is one passage, identified by its number. A document with a repeated number, or with a clause that has no text, MUST be refused.

#### Scenario: One clause, one passage

- GIVEN a document with three numbered clauses
- WHEN it is loaded
- THEN there are three passages, each with its number and its complete text

#### Scenario: Repeated clause number

- GIVEN a document with two clauses that have the same number
- WHEN it is loaded
- THEN loading fails and names the number

### Requirement: Policy consistent with the capacity rule

**Slice**: R1

The document MUST state the rule that the code applies:

| Topic | What the document states |
|---|---|
| Cap | 40% of net pay plus current loan discounts, minus those discounts, never below zero |
| Period | The pay period of the receipt, never converted to a month |
| Current loans | Codes 009, 010 and 011 always; code 004 only by its concept |
| Not loans by name alone | Savings, dues and insurance |
| No amount | Extraordinary payroll, or a required field in review |
| Rounding | Once, to the cent |
| Example | Net pay 10,000.00 and current loans 2,000.00 give 2,800.00 |

An automated test MUST read the percentage, the codes and the example from the document and compare them with the configured policy and the result of the capacity rule.

#### Scenario: Example matches the code

- GIVEN the net pay and current loans printed in the example of the document
- WHEN the capacity rule runs with the configured policy
- THEN the result is the amount printed in the example, 2,800.00

#### Scenario: Document and code differ

- GIVEN a document that states a cap other than the configured one
- WHEN the consistency test runs
- THEN it fails

### Requirement: Lexical retrieval

**Slice**: R3

Lexical retrieval (BM25) MUST rank passages, the most relevant first, by the words they share with the question. Case, accents and Spanish inflection MUST NOT prevent a match, and words without meaning of their own, such as articles, MUST NOT count as one. A passage that shares no word with the question is not in this ranking. The same question and document MUST always give the same ranking, without a network call or credentials.

It is one of the two rankings of the hybrid. Used alone, it MUST return at most 5 passages, and only the evaluation uses it that way.

#### Scenario: Inflected word

- GIVEN a document where only one clause contains `préstamos`, and the question `PRÉSTAMO`
- WHEN passages are retrieved with BM25 alone
- THEN that clause is the only passage

#### Scenario: Equal relevance

- GIVEN two clauses with the same lexical relevance for a question
- WHEN passages are retrieved twice with BM25 alone
- THEN both runs return them in the same order

#### Scenario: No shared word

- GIVEN a question that shares only articles and prepositions with the document
- WHEN passages are retrieved with BM25 alone
- THEN there are none

### Requirement: Hybrid retrieval

**Slice**: R3b

The answer path MUST retrieve with a hybrid of two rankings of the same clauses:

| Ranking | Order | Clauses in it |
|---|---|---|
| Lexical | BM25, as in the previous requirement | Those that share a word with the question |
| Embeddings | Exact cosine similarity between the vector of the question and that of each clause | All |

The two rankings MUST be fused by reciprocal rank fusion with a constant of 60 and equal weight. Each ranking contributes only its first 5 positions, the number of passages sent, or fewer when it has fewer; the lexical one may contribute none. The score of a clause is the sum of 1 / (60 + position) over the rankings that contain it within those first 5, with positions that start at 1.

The hybrid MUST order the clauses by score, highest first, and return the first 5, or all of them when there are fewer. A tie, in the embeddings ranking or in the fusion, MUST be resolved by clause number, lowest first. The constant, the equal weight and the depth of 5 MUST be fixed before the hybrid is measured, and MUST NOT be tuned afterwards.

The complete rankings MUST NOT be fused. The lexical ranking holds only the clauses that share a word with the question, and the other holds all of them. With 20 clauses, one in both complete rankings would score at least 2/80 and one in the embeddings ranking alone at most 1/61, so a clause without a shared word could never be sent when BM25 ranks five or more.

The same policy, question and vectors MUST give the same passages in the same order on any machine. Retrieval MUST NOT use a network call, credentials, an embeddings API or a billable service. BM25 alone, embeddings alone and the hybrid MUST be interchangeable without changing the domain.

#### Scenario: Clause only in the embeddings ranking

- GIVEN a lexical ranking of ten clauses without clause 2, an embeddings ranking with clause 2 first, and no clause in the first 5 of both
- WHEN passages are retrieved with the hybrid
- THEN clause 2 is one of the 5 passages

#### Scenario: Both rankings count

- GIVEN a clause in position 5 of both rankings and another in position 1 of only one of them
- WHEN they are fused
- THEN the first clause, with 2/65, is before the second, with 1/61

#### Scenario: Position beyond the first five

- GIVEN a clause in position 1 of the embeddings ranking and position 6 of the lexical one
- WHEN they are fused
- THEN its score is 1/61, because position 6 adds nothing

#### Scenario: Lexical ranking with fewer than five clauses

- GIVEN a lexical ranking of clauses 4 and 9, and an embeddings ranking that starts with 1, 2, 3, 5 and 6
- WHEN passages are retrieved with the hybrid
- THEN they are clauses 1, 4, 2, 9 and 3, in that order

#### Scenario: Empty lexical ranking

- GIVEN a question that shares no word with any clause
- WHEN passages are retrieved with the hybrid
- THEN they are the first 5 of the embeddings ranking, in the same order

#### Scenario: Tie in the fusion

- GIVEN clause 7 first in the lexical ranking and second in the other, and clause 3 second and first
- WHEN they are fused
- THEN clause 3 is before clause 7

### Requirement: Committed vectors

**Slice**: R3b

The vectors of every clause, frozen question and trial question MUST be committed. Each vector MUST be tied to the identifier of the embedding model and to a hash of the exact text that was embedded, including anything added to the clause or question before embedding it.

A vector is stale when its text or the configured model is no longer the one it is tied to. A missing, stale or malformed vector MUST be an error that names the clause number or question id. When the vectors cannot be parsed at all, they fail as a whole and no id is named. A bad vector MUST NOT be ignored, replaced or computed during the evaluation. Vectors of different models MUST NOT be compared.

The tests, `eval run`, `eval run --check` and CI MUST NOT need, download or run the embedding model. A local command MUST regenerate the vectors with it, without credentials or a billable call.

#### Scenario: Clause changed

- GIVEN committed vectors and a clause 9 whose text was edited afterwards
- WHEN the vectors are loaded
- THEN loading fails and names clause 9 as stale

#### Scenario: Question without a vector

- GIVEN a frozen or trial question with no committed vector
- WHEN the vectors of the evaluation are loaded
- THEN loading fails and names the question id

#### Scenario: Embedding model changed

- GIVEN vectors made with a model other than the configured one
- WHEN they are loaded
- THEN loading fails because they are stale

#### Scenario: Model not installed

- GIVEN valid committed vectors and an environment without the embedding model
- WHEN a frozen question is retrieved
- THEN the passages are the same as with the model installed

### Requirement: Question without a committed vector

**Slice**: R3b

Outside the evaluation, a question whose exact text has no committed vector MUST be embedded with the configured local model, and compared with the committed vectors of the clauses. Its vector MUST NOT be logged or stored, because the question could hold personal data.

When the model is not installed or cannot run, the question MUST end in a typed error that identifies this cause, before any LLM call. It is an error, not one of the three outcomes: nothing was learned about the policy. The system MUST NOT fall back to BM25 alone, and MUST NOT download the model while it answers. Getting the model is a separate, explicit step.

A fake embedding model MUST be usable in its place without changing the domain.

#### Scenario: New question, model installed

- GIVEN a question with no committed vector and the configured model available
- WHEN it is asked
- THEN it is embedded locally and its passages come from the hybrid

#### Scenario: New question, model not installed

- GIVEN a question with no committed vector and no embedding model
- WHEN it is asked
- THEN it ends in the typed error of the missing model, not in `NotInPolicy` or a withheld answer
- AND no passage is retrieved with BM25 alone and the LLM is not called

### Requirement: Answer contract

**Slice**: R2 (contract), R4 (LLM)

The LLM MUST receive only the question and the retrieved passages, and MUST return an answer or null, plus citations. Each citation has the number of a passage and a literal quote from it. The prompt MUST ask for null when the passages do not answer, or when the question needs a calculation or a decision about a loan. It MUST also ask for figures copied as digits and for no clause numbers in the answer.

Fake, replay and real answer writers MUST be interchangeable without changing the domain.

#### Scenario: Response outside the contract

- GIVEN a response that is malformed, adds a field such as `approved` or has a blank answer
- WHEN it is processed
- THEN no part of it is shown and the answer is withheld

### Requirement: Ordered checks

**Slice**: R2

Code MUST apply these checks in order. The first one that applies decides the outcome, and each covers every citation before the next one starts:

| # | Condition | Outcome |
|---|---|---|
| 1 | No passage was retrieved | `NotInPolicy`, without calling the LLM |
| 2 | The response is outside the contract, was refused or was cut | Withheld: invalid response |
| 3 | The answer is null | `NotInPolicy` |
| 4 | There is no citation | Withheld: no citation |
| 5 | A cited passage was not sent | Withheld: unknown passage |
| 6 | A quote is too short or is not in its cited passage | Withheld: quote not found |
| 7 | A number written in digits in the answer is in none of its quotes | Withheld: unsupported number |
| 8 | None of the above | `Answered` |

Check 6 MUST compare as the Milestone 1 evidence rule does: Unicode form and whitespace are ignored, case and accents are not, and a quote that cuts a number does not match. The minimum length MUST be fixed in code and MUST reject a quote that is only a figure, such as `40%`. Check 7 MUST compare complete numbers as printed: `40` is not in `140`.

Check 1 is a contract of the use case, whichever retriever it receives. The hybrid always returns passages for a policy with clauses, even when none of them answers, so an unanswerable question depends on the null answer of check 3 and on the checks after it.

#### Scenario: Verified answer

- GIVEN an answer with `40%` and a citation of a sent passage whose literal quote contains `40%`
- WHEN it is checked
- THEN the outcome is `Answered`, with the answer, the clause number and the quote

#### Scenario: Nothing retrieved

- GIVEN a retriever that returns no passage for a question
- WHEN it is asked
- THEN the outcome is `NotInPolicy` and the LLM is not called

#### Scenario: The model finds no answer

- GIVEN retrieved passages and a response whose answer is null
- WHEN it is checked
- THEN the outcome is `NotInPolicy`

#### Scenario: Answer without evidence

- GIVEN an answer with no citation
- WHEN it is checked
- THEN it is withheld because there is no citation

#### Scenario: Quote from another passage

- GIVEN two sent passages and a citation of the first whose quote is only in the second
- WHEN it is checked
- THEN the answer is withheld because the quote was not found

#### Scenario: One bad citation among several

- GIVEN an answer with one valid citation and one of a passage that was not sent
- WHEN it is checked
- THEN the answer is withheld because of an unknown passage

#### Scenario: Computed figure

- GIVEN an answer with `4,800.00` and valid quotes that do not contain it
- WHEN it is checked
- THEN the answer is withheld because of an unsupported number

### Requirement: Three distinct outcomes

**Slice**: R2

Every processed question MUST end in exactly one of `Answered`, `NotInPolicy` or withheld. A failed check does not prove that the policy is silent, so a withheld answer MUST NOT be presented as `NotInPolicy`. It MUST carry its reason and MUST NOT carry the rejected answer. A call that ends without a response MUST be an error, not an outcome.

| Outcome | Message for the analyst |
|---|---|
| `NotInPolicy` | "No se encontró la respuesta en la política." |
| Withheld | "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento." |

#### Scenario: Withheld is not "not in the policy"

- GIVEN an answer withheld by any check
- WHEN its message is requested
- THEN it is the withheld message, not the `NotInPolicy` one
- AND the rejected answer is not available in the result

### Requirement: Limits of the checks

**Slice**: R2, R5

The checks prove that a quote exists, not that it supports the answer. They also do not cover numbers written in words. The system MUST NOT claim otherwise in its documentation or messages. These errors are measured as `policy-evaluation` defines.

#### Scenario: Real but irrelevant quote

- GIVEN an answer without digits and a literal quote from a sent passage about another topic
- WHEN it is checked
- THEN the outcome is `Answered`, and only the evaluation can count it as wrong

### Requirement: Recorded and replayed answers

**Slice**: R4

Each recording MUST keep the answer and citations as the model returned them, before the checks, or the rejection code, plus the model identifier, token counts, call latency and date. The checks MUST run again on every replay.

A recording MUST be replayed only when the question, the passages sent and their order, the prompt, the response schema and the model are the ones recorded. Otherwise replay MUST fail and MUST NOT call the real model. The Milestone 1 recordings MUST remain valid without changes.

The embedding model and the vectors are not part of what identifies a recording. A change of either makes a recording stale when it changes the message sent to the LLM, which holds the passages, as a change of the policy, the retriever or the passage count does.

#### Scenario: Replay without credentials

- GIVEN a valid recording and no credentials
- WHEN the question is asked in replay mode
- THEN the recorded response is checked and no network call is made

#### Scenario: Passages changed

- GIVEN a recording made with five passages
- WHEN a change of the policy, the retriever, the embedding model, the committed vectors or the passage count alters what is sent
- THEN replay fails and reports that a new recording is needed

#### Scenario: Vectors changed, same message

- GIVEN a valid recording and regenerated vectors that leave the message sent to the LLM unchanged
- WHEN replay runs
- THEN the recording is still valid

#### Scenario: Prompt or model changed

- GIVEN a recording made with an earlier prompt or another model
- WHEN replay runs
- THEN it fails and reports that a new recording is needed

### Requirement: Shared spending limit

**Slice**: R4

Receipts and policy questions MUST share one ledger, and their total spend MUST stay at or below USD 5, checked before every call. This limit includes what Milestone 1 already spent. Every real call MUST be counted, trial calls and rejected responses included. A model without a known price MUST NOT be called.

Every paid run, trial or published, MUST be requested explicitly and needs the user's approval at that time, confirmed when it starts. An earlier approval, Milestone 1's included, does not cover it. Real answers come from the Anthropic API; a run that asks for a provider without an answer writer MUST stop before any call.

#### Scenario: Run not approved

- GIVEN a real run of policy questions without the approval
- WHEN it starts
- THEN it stops before any model call

#### Scenario: Receipts count against the limit

- GIVEN USD 4.99 spent on receipts and a policy question that could cost USD 0.02
- WHEN the call is about to be made
- THEN the run stops without making it
- AND the recordings already made are kept

#### Scenario: Question already recorded

- GIVEN a question with a valid recording
- WHEN an approved run includes it
- THEN it is not called again

### Requirement: Trial calls kept apart

**Slice**: R4

Trial questions MUST NOT belong to the frozen question set. Their recordings MUST be committed in their own file, `recordings/policy-trials.jsonl`. The recordings of a trial run whose prompt version was dropped MAY be left out, because nothing can replay them; their calls MUST stay in the spend ledger, and the README MUST count them as trial calls and say that a prompt version was dropped (amended 2026-12-30, after the second trial run). The published file, `recordings/policy-answers.jsonl`, MUST hold only recordings of frozen questions.

#### Scenario: Trial call

- GIVEN an approved trial run with one question
- WHEN the call ends
- THEN its recording is in the trial file, the published file is unchanged and the ledger has one more call

### Requirement: No question text in logs

**Slice**: R2 onward, including the command line

An analyst could type personal data in a question. Logs and error messages MUST contain only a hash of the question or the id of an evaluation question, outcome and reason codes, counts and exception types. They MUST NOT contain the question, the answer or a quote.

#### Scenario: Question with personal data

- GIVEN a question that contains the synthetic RFC `ZUQX850230AB4`
- WHEN it is processed, or its processing raises an error
- THEN the log has its hash and the outcome code or exception type
- AND it has neither the RFC nor any other text of the question
