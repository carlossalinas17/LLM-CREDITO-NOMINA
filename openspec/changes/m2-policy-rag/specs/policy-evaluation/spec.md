# Policy Evaluation Specification

## Purpose

The command that publishes the receipt results also measures the policy answers against a frozen question set and publishes them in the README.

**Cut line**: R1 to R5. A comparison with local embeddings (R6) is optional and adds no requirement here.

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

**Slice**: R1 to R4

The question set MUST be committed before the prompt is written. The policy, with its figures approved by the user, the questions, the retriever, the passage count and the prompt MUST be committed before the published paid run. Prompt trials MUST use only trial questions.

Retrieval MAY be measured on the frozen questions before the paid run, because it makes no call. A later change that alters what is sent to the model requires a new approved run.

#### Scenario: Trial question in the frozen set

- GIVEN a trial question whose text is also in the frozen set
- WHEN the trial questions are validated
- THEN validation fails before any call

### Requirement: Answer metrics

**Slice**: R3 (clause retrieved), R5 (the rest)

The evaluation MUST report, by code and without an LLM as judge:

| Metric | Definition | Out of |
|---|---|---|
| Clause retrieved (hit@5) | An accepted clause is among the passages retrieved | Answerable |
| Correct answers | `Answered`, with every required fact and at least one accepted clause cited | Answerable |
| Answerable but not answered | `NotInPolicy` or withheld | Answerable |
| Correctly not answered | `NotInPolicy` or withheld | Unanswerable and calculation |
| **Wrong and shown** | `Answered` when no answer was expected, or without a required fact or an accepted clause | All |
| Valid citations before the check | Citations that pass checks 5 and 6 of `policy-questions` | All citations returned with an answer |

"Wrong and shown" is the main indicator. Facts MUST be matched ignoring case, accents and whitespace, and never inside a longer number. Citation validity MUST be measured on what the model returned, because after the check it is always complete.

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

Cost and latency MUST come from the recorded real calls, never from the replay, and MUST be computed and labeled as for receipts. The table MUST state the number of calls. A question for which nothing is retrieved has no call, so it MUST NOT be averaged as zero.

#### Scenario: Question without a call

- GIVEN 20 questions, one of which retrieves no passage
- WHEN cost and latency are computed
- THEN they cover 19 calls, and the table states 19

### Requirement: One run publishes both evaluations

**Slice**: R5

`eval run` MUST replay receipts and policy questions without a call or credentials, and MUST write the policy section inside the existing results block of the README, after the receipt tables. The receipt tables and the text outside the block MUST NOT change because of this section. The result MUST be the same on any machine with the locked dependencies.

If a recording of either evaluation is missing, invalid or stale, the command MUST fail and leave the README unchanged. For a missing or stale recording it MUST name the receipt or question id. A recording file with a line that cannot be parsed fails as a whole, as it does in Milestone 1, and the command names no id for it. A question for which nothing is retrieved needs no recording.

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

- GIVEN a question for which nothing is retrieved and that has no recording
- WHEN the command runs
- THEN it does not fail for that question, which is scored as `NotInPolicy`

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

`eval run --check` MUST write nothing. It MUST fail when the results block is stale, when a recording is missing, invalid or stale, or when a published recording of receipts or questions is unused. It MUST ignore the trial recordings. CI MUST run it without credentials.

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
- that retrieval is lexical (BM25). It MUST NOT be described as semantic or vector search;
- that a policy of this size would fit in the prompt, so the retrieval is there to demonstrate the method;
- that the policy is fictitious, and that the same author wrote the policy, the questions and the prompt;
- how many trial calls and how many published paid runs were made;
- every adjustment of the retriever or the passage count made after measuring on the frozen questions, or that there was none;
- that a real quote may not support its answer, and that the evaluation detects this only through the required facts and accepted clauses: a false statement next to the right facts is not detected.

#### Scenario: Retriever adjusted after measuring

- GIVEN a retriever changed after its hit@5 was measured on the frozen questions
- WHEN the README is published
- THEN it says what was adjusted and that the published questions were used to do it

#### Scenario: No adjustment

- GIVEN a retriever that did not change after it was measured
- WHEN the README is published
- THEN it says that there was no adjustment
