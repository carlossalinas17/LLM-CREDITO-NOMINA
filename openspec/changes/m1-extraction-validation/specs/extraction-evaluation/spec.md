# Extraction Evaluation Specification

## Purpose

One command measures extraction against known values and regenerates the README results table.

**Cut line**: S8 is presentable without S9.

## Requirements

### Requirement: Fair scoring

**Slice**: S8

Untampered receipts MUST be processed from the document alone; their XML is used only to score. Otherwise the XML comparison would catch every error and hide the real error rate. Tampered receipts MUST be scored separately and MAY supply the XML when their label requires it.

#### Scenario: XML withheld from the pipeline

- GIVEN an untampered receipt whose extracted employer name is wrong
- WHEN it is evaluated
- THEN the XML comparison does not run
- AND the value is scored as wrong

### Requirement: Extraction metrics

**Slice**: S8

For each field, over untampered receipts, the evaluation MUST report:

| Metric | Definition |
|---|---|
| Accuracy | Values equal to the expected value ÷ all values |
| Sent to review | Values in review ÷ all values |
| **Wrong and not sent to review** | Wrong values not in review ÷ all values |

A missing value that was expected counts as wrong. The evaluation MUST also report the share of receipts sent to review.

#### Scenario: Errors in and out of review

- GIVEN 10 receipts where the RFC is correct in 8, wrong and in review in 1, and wrong and accepted in 1
- WHEN the RFC metrics are computed
- THEN accuracy is 80%, sent to review is 10%, and wrong and not sent to review is 10%

### Requirement: Tampered receipt results

**Slice**: S8

The table MUST report how many tampered receipts produced their expected review outcome.

#### Scenario: One tampered receipt missed

- GIVEN 4 tampered receipts, one of which was accepted
- WHEN the evaluation runs
- THEN the table reports 3 of 4 detected

### Requirement: Cost and latency per document

**Slice**: S8

Cost and latency MUST come from the recorded real calls, never from the replay. Cost MUST be computed by code from recorded tokens and the stated model prices. The table MUST label latency as model call time.

#### Scenario: Cost from recorded tokens

- GIVEN a recording with 2,000 input and 500 output tokens, at USD 1 and USD 5 per million
- WHEN its cost is computed
- THEN it is USD 0.0045

### Requirement: One command regenerates the table

**Slice**: S8

One command MUST replay the recordings and replace only the results table in the README. The result MUST be the same on any machine with the locked dependencies. If a recording is missing or invalid, the command MUST fail and leave the README unchanged. A results table MUST NOT be published from fake responses.

#### Scenario: Repeated run

- GIVEN valid recordings for the whole corpus and no AWS credentials
- WHEN the command runs twice
- THEN both runs produce the same table
- AND the rest of the README is unchanged

#### Scenario: Missing recording

- GIVEN a corpus receipt with no valid recording
- WHEN the command runs
- THEN it fails, names the document id and leaves the README unchanged

### Requirement: Stated limits

**Slice**: S8

Next to the table, the README MUST state in Spanish the model, the recording date, the corpus size, that the data is synthetic and that the results apply only to the layouts tested. Until S9 is delivered, it MUST say that only digital PDFs were evaluated.

#### Scenario: Release without S9

- GIVEN Milestone 1 is released without S9
- WHEN the README is read
- THEN it says that only digital PDFs were evaluated

### Requirement: Results by document type

**Slice**: S9 (after the cut line)

When the corpus includes scans, the metrics MUST be reported separately for digital PDFs and scans.

#### Scenario: Scans evaluated

- GIVEN a corpus with digital PDFs and scans
- WHEN the command runs
- THEN the table shows separate results for each type
