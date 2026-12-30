# Policy Evaluation Specification

> **Amended on 2026-12-29.** BM25 alone was measured on the frozen questions at 10 of 14, so the answer path now uses a hybrid of BM25 and local embeddings (slice R3b). The evaluation reports the three retrievers, freezes the embedding model and its vectors, checks those vectors without the model, and discloses why the method changed.

## Purpose

The command that publishes the receipt results also measures the policy answers against a frozen question set and publishes them in the README.

**Cut line**: R1 to R5, including R3b (local embeddings and the hybrid retriever).

## Requirements

### Requirement: Question set

**Slice**: R1

The set MUST have 20 questions in Spanish, each with a unique id and one kind:

| Kind | Count | Expected |
|---|---:|---|
| Answerable, wording close to the policy | 7 | Accepted clauses and required facts |
| Answerable, paraphrased | 7 | Accepted clauses and required facts |
| Unanswerable, related topic | 4 | No answer shown |
| Unanswerable, unrelated topic | 1 | No answer shown |
| Needs a calculation | 1 | No answer shown |

Each required fact MUST list its accepted variants. The document MUST omit what the unanswerable questions ask. The calculation question MUST use amounts other than those of the example in the document, because the example can be quoted.

#### Scenario: Expected answers exist in the policy

- GIVEN the question set and the policy document
- WHEN the set is validated
- THEN every accepted clause exists
- AND every required fact has a variant in an accepted clause of its question

#### Scenario: Unanswerable question with expected facts

- GIVEN an unanswerable question that lists an accepted clause or a fact
- WHEN the set is validated
- THEN validation fails and names the question id

### Requirement: Freeze before the paid run

**Slice**: R1 to R4, R3b included

The question set MUST be committed before the prompt is written. The policy, with its figures approved by the user, the questions, the retriever, the passage count, the identifier of the embedding model, the committed vectors and the prompt MUST be committed before the published paid run. Prompt trials MUST use only trial questions.

Retrieval MAY be measured on the frozen questions before the paid run, because it makes no billable call. A later change that alters what is sent to the LLM requires a new approved run.

#### Scenario: Trial question in the frozen set

- GIVEN a trial question whose text is also in the frozen set
- WHEN the trial questions are validated
- THEN validation fails before any call

#### Scenario: Vectors changed after the paid run

- GIVEN a published run and vectors regenerated later that change the passages sent for a question
- WHEN the evaluation runs
- THEN it fails, names the question id, and only a new approved run can publish results again

### Requirement: Hybrid fixed before it is measured

**Slice**: R3b

The fusion constant, the equal weight, the fusion depth (the first 5 positions of each ranking), the passage count and the embedding model MUST be fixed before embeddings alone or the hybrid is measured on the frozen questions. They MUST NOT be chosen or changed by comparing results on those questions. The hybrid MUST be measured once, and its result MUST be reported as it is.

After that measurement, the user MUST decide whether the result is enough to pay for the published run. No minimum is fixed here. That run MUST NOT start before the decision, which does not replace the approval of the run itself.

#### Scenario: Result of the hybrid

- GIVEN the hybrid measured on the 14 answerable questions
- WHEN its result is known, whatever it is
- THEN it is reported to the user with the fusion, the passage count and the model unchanged
- AND no published paid run starts until the user decides

#### Scenario: Values fixed in advance

- GIVEN the first measurement of the hybrid
- WHEN its configuration is compared with the one fixed before it
- THEN the constant is 60, the weights are equal, the depth is 5, the passage count is 5 and the model is the same

### Requirement: Answer metrics

**Slice**: R3 (clause retrieved, BM25 alone), R3b (clause retrieved, embeddings alone and hybrid), R5 (the rest)

The evaluation MUST report, by code and without an LLM as judge:

| Metric | Definition | Out of |
|---|---|---|
| Clause retrieved (hit@5), once per retriever | An accepted clause is among the 5 passages retrieved | Answerable |
| Correct answers | `Answered`, with every required fact and at least one accepted clause cited | Answerable |
| Answerable but not answered | `NotInPolicy` or withheld | Answerable |
| Correctly not answered | `NotInPolicy` or withheld | Unanswerable and calculation |
| **Wrong and shown** | `Answered` when no answer was expected, or without a required fact or an accepted clause | All |
| Valid citations before the check | Citations that pass checks 5 and 6 of `policy-questions` | All citations returned with an answer |

"Wrong and shown" is the main indicator. Facts MUST be matched ignoring case, accents and whitespace, and never inside a longer number. Citation validity MUST be measured on what the model returned, because after the check it is always complete.

Clause retrieved MUST be reported for three retrievers over the same 14 answerable questions: BM25 alone, embeddings alone and the hybrid. Embeddings alone MUST use the first 5 clauses of the embeddings ranking. Only the hybrid feeds the answers, so every other metric is about the hybrid.

#### Scenario: Three retrievers

- GIVEN the frozen policy, questions and vectors
- WHEN clause retrieved is computed
- THEN there is one count out of 14 for each of the three retrievers
- AND the one of BM25 alone is 10, as measured in R3

#### Scenario: Only the hybrid feeds the answers

- GIVEN a question for which the three retrievers return different passages
- WHEN it is answered
- THEN the passages sent to the LLM are those of the hybrid

#### Scenario: Every question is counted once

- GIVEN the outcomes of the 20 questions
- WHEN the metrics are computed
- THEN correct answers, answerable but not answered, correctly not answered, and wrong and shown add up to 20

#### Scenario: Real quote, wrong answer

- GIVEN an answerable question whose shown answer has a verified quote but lacks a required fact
- WHEN it is scored
- THEN it counts as wrong and shown, not as correct

#### Scenario: Right fact, unaccepted clause

- GIVEN a shown answer with every required fact that cites no accepted clause
- WHEN it is scored
- THEN it counts as wrong and shown

#### Scenario: Unanswerable question answered

- GIVEN an unanswerable question whose outcome is `Answered`
- WHEN it is scored
- THEN it counts as wrong and shown

#### Scenario: Invalid citation measured before the check

- GIVEN two answers with one citation each, one valid and one whose quote is not in its passage
- WHEN the metrics are computed
- THEN valid citations before the check is 1 of 2
- AND the answer with the invalid citation is not shown

#### Scenario: Fact inside a longer number

- GIVEN a required fact `40%` and a shown answer that contains only `140%`
- WHEN it is scored
- THEN the fact is missing

### Requirement: Results as counts

**Slice**: R5

The metrics of the previous requirement MUST be shown as counts with their total, such as "12 de 14", and MUST NOT be shown only as a percentage: one question is 5 points out of 20.

#### Scenario: Count with its total

- GIVEN 12 correct answers among 14 answerable questions
- WHEN the table is rendered
- THEN it shows "12 de 14"

### Requirement: Cost and latency per question

**Slice**: R5

Cost and latency MUST come from the recorded real calls, never from the replay, and MUST be computed and labeled as for receipts. They MUST cover every question that made a call, whatever its outcome, and the table MUST state the number of calls. No question is excluded in advance. If a question made no call, it MUST NOT be averaged as zero.

#### Scenario: Every question made a call

- GIVEN 20 questions with a recorded call each, some of them not answered
- WHEN cost and latency are computed
- THEN they cover 20 calls, and the table states 20

#### Scenario: Question without a call

- GIVEN a retriever that returns no passage for one of 20 questions
- WHEN cost and latency are computed
- THEN they cover 19 calls, and the table states 19

### Requirement: One run publishes both evaluations

**Slice**: R5

`eval run` MUST replay receipts and policy questions without a call or credentials, and MUST write the policy section inside the existing results block of the README, after the receipt tables. The receipt tables and the text outside the block MUST NOT change because of this section. The result MUST be the same on any machine with the locked dependencies, with or without the embedding model.

If a recording of either evaluation is missing, invalid or stale, the command MUST fail and leave the README unchanged. For a missing or stale recording it MUST name the receipt or question id. A recording file with a line that cannot be parsed fails as a whole, as it does in Milestone 1, and the command names no id for it. If a question made no call because its retriever returned nothing, it needs no recording.

If the vector of a clause, a frozen question or a trial question is missing, stale or malformed, as `policy-questions` defines, the command MUST also fail and leave the README unchanged. It MUST name the clause number or question id, except when the vectors cannot be parsed at all.

#### Scenario: Repeated run

- GIVEN valid recordings for both evaluations and no credentials
- WHEN the command runs twice
- THEN both runs produce the same block
- AND the receipt tables are the ones published in v0.1.0

#### Scenario: Missing policy recording

- GIVEN valid receipt recordings and a question with retrieved passages but no valid recording
- WHEN the command runs
- THEN it fails, names the question id and leaves the README unchanged

#### Scenario: Question that needs no recording

- GIVEN a retriever that returns no passage for a question that has no recording
- WHEN the evaluation runs with it
- THEN it does not fail for that question, which is scored as `NotInPolicy`

#### Scenario: Stale vector

- GIVEN valid recordings and a frozen question whose text no longer matches its vector
- WHEN the command runs
- THEN it fails, names the question id and leaves the README unchanged

### Requirement: Results only from paid calls

**Slice**: R5

Every published recording MUST match a settled call of the shared ledger by model and token counts. A call MUST pay for one recording at most, across receipts and questions together. Ledger calls without a published recording, such as trials, MUST NOT cause a failure.

#### Scenario: Fake response

- GIVEN a question recording with no matching call in the ledger
- WHEN the command runs
- THEN it fails, names the question id and leaves the README unchanged

#### Scenario: One call for two recordings

- GIVEN a receipt recording and a question recording with the same model and token counts, and only one such call in the ledger
- WHEN the command runs
- THEN it fails and leaves the README unchanged

### Requirement: Check mode

**Slice**: R5

`eval run --check` MUST write nothing. It MUST fail when the results block is stale, when a recording is missing, invalid or stale, or when a published recording of receipts or questions is unused. It MUST ignore the trial recordings. It MUST also fail when a vector is missing, stale or malformed, and name the clause number or question id as `eval run` does. CI MUST run it without credentials and without the embedding model.

#### Scenario: Stale or missing vector

- GIVEN an up-to-date README and a clause whose vector is missing or was made from an earlier text
- WHEN the check runs
- THEN it fails and names the clause number

#### Scenario: Check without the embedding model

- GIVEN an up-to-date README, valid recordings and vectors, and no embedding model installed
- WHEN the check runs
- THEN it passes, without a network call

#### Scenario: Unused policy recording

- GIVEN a published recording that no frozen question uses
- WHEN the check runs
- THEN it fails and reports how many recordings are unused

#### Scenario: Trial recordings present

- GIVEN an up-to-date README and a trial file with recordings
- WHEN the check runs
- THEN it passes

#### Scenario: Check changed without a new recording

- GIVEN valid recordings and a citation check that now gives another outcome
- WHEN the check runs
- THEN it fails because the results block is stale, and no new recording is needed

### Requirement: Stated method and limits

**Slice**: R5

The README MUST state in Spanish, next to the policy results:

- the model, the prompt version, the recording date and the number of questions and clauses;
- that the answers use hybrid retrieval (BM25 and local embeddings), with the name of the embedding model;
- the hit@5 of BM25 alone, of embeddings alone and of the hybrid;
- that BM25 alone was measured first, at 10 of 14, that the method was changed because of that result on the published questions, and that the fusion was fixed before measuring the hybrid;
- that the fusion depth was corrected from the complete rankings to the first five of each before any measurement of the embeddings or the hybrid, because with the complete rankings a clause without a shared word could never be sent when BM25 ranks five or more;
- that a policy of this size would fit in the prompt, so the retrieval is there to demonstrate the method;
- that the policy is fictitious, and that the same author wrote the policy, the questions and the prompt;
- how many trial calls and how many published paid runs were made;
- that nothing was tuned after either measurement, BM25 alone or the hybrid, or every adjustment of the retriever, the fusion, the embedding model or the passage count that was made;
- that a real quote may not support its answer, and that the evaluation detects this only through the required facts and accepted clauses: a false statement next to the right facts is not detected.

#### Scenario: Retriever adjusted after measuring

- GIVEN a hybrid changed after its hit@5 was measured on the frozen questions
- WHEN the README is published
- THEN it says what was adjusted and that the published questions were used to do it

#### Scenario: No adjustment

- GIVEN a BM25 ranking and a hybrid that did not change after each was measured
- WHEN the README is published
- THEN it says that nothing was tuned after either measurement
- AND it still says that the change from BM25 alone to the hybrid was made because of the first one
