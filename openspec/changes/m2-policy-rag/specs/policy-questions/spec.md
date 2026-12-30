# Policy Questions Specification

## Purpose

An analyst asks about the credit policy and gets an answer with verified citations, or a clear statement that there is none to show. The LLM writes; code retrieves, checks the citations and decides what is shown.

**Cut line**: R1 to R5. Local embeddings (R6) and the Bedrock answer writer (R7) are optional and add no requirement here.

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

Retrieval MUST return at most 5 passages, the most relevant first, by the words they share with the question. Case, accents and Spanish inflection MUST NOT prevent a match, and words without meaning of their own, such as articles, MUST NOT count as one. The same question and document MUST always give the same passages in the same order, without a network call or credentials.

#### Scenario: Inflected word

- GIVEN a document where only one clause contains `préstamos`, and the question `PRÉSTAMO`
- WHEN passages are retrieved
- THEN that clause is the only passage

#### Scenario: Equal relevance

- GIVEN two clauses with the same relevance for a question
- WHEN passages are retrieved twice
- THEN both runs return them in the same order

#### Scenario: No shared word

- GIVEN a question that shares only articles and prepositions with the document
- WHEN passages are retrieved
- THEN there are none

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

#### Scenario: Verified answer

- GIVEN an answer with `40%` and a citation of a sent passage whose literal quote contains `40%`
- WHEN it is checked
- THEN the outcome is `Answered`, with the answer, the clause number and the quote

#### Scenario: Nothing retrieved

- GIVEN a question for which no passage is retrieved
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

#### Scenario: Replay without credentials

- GIVEN a valid recording and no credentials
- WHEN the question is asked in replay mode
- THEN the recorded response is checked and no network call is made

#### Scenario: Passages changed

- GIVEN a recording made with five passages
- WHEN a change of the policy, the retriever or the passage count alters what is sent
- THEN replay fails and reports that a new recording is needed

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

Trial questions MUST NOT belong to the frozen question set. Their recordings MUST be committed in their own file, `recordings/policy-trials.jsonl`. The published file, `recordings/policy-answers.jsonl`, MUST hold only recordings of frozen questions.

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
