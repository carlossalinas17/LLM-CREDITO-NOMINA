# Receipt Extraction Specification

## Purpose

The LLM maps source text to a fixed schema, with evidence, and does nothing else. Real model calls are approved, capped and recorded; everything else replays them.

## Requirements

### Requirement: Fixed extraction schema

**Slice**: S3 (schema), S7 (LLM mapping)

Extraction MUST produce exactly these fields:

| Field | Required |
|---|---|
| Employee name, RFC, CURP | Yes |
| Employer name | Yes |
| Period start, period end | Yes |
| Payroll type (ordinary or extraordinary) | Yes |
| Total earnings, total deductions, net pay | Yes |
| Earning lines: concept, amount | Yes |
| Deduction lines: SAT code, concept, amount | Yes |
| Total other payments | No |
| Other payment lines: concept, amount | No; required when total other payments is present |

A missing required field MUST go to review. Absent other payments MUST stay empty and MUST NOT go to review for being absent.

#### Scenario: Missing required field

- GIVEN a response with no CURP
- WHEN the receipt is processed
- THEN the CURP is empty and in review

#### Scenario: No other payments

- GIVEN a receipt that prints no other payments and whose totals agree
- WHEN it is processed
- THEN other payments is empty and not in review

### Requirement: Values as printed, with evidence

**Slice**: S7

The LLM MUST return each value as printed, with the source fragment it came from. It MUST NOT compute, convert, classify loans or approve anything; code does that. A value MUST NOT be invented.

#### Scenario: Amount as printed

- GIVEN source text with `NETO A PAGAR 10,000.00`
- WHEN the response returns `10,000.00` with that fragment
- THEN code converts it to 1,000,000 cents

#### Scenario: Response outside the schema

- GIVEN a response that is malformed or adds a field such as `approved`
- WHEN it is processed
- THEN none of its values are accepted and the receipt goes to review

### Requirement: Interchangeable model providers

**Slice**: S7

The Bedrock, replay and fake providers MUST be interchangeable without changing the domain. Tests and replays MUST NOT need AWS credentials.

#### Scenario: Replay without credentials

- GIVEN a recorded response and no AWS credentials
- WHEN the receipt is processed in replay mode
- THEN the recorded response is used and no network call is made

### Requirement: Recording validity

**Slice**: S7

Each recording MUST keep the response, model identifier, token counts, call latency and date. It MUST be replayed only when the model, prompt, schema and source text are the ones recorded. Otherwise replay MUST fail and MUST NOT call the real model.

#### Scenario: Prompt changed

- GIVEN a recording made with an earlier prompt
- WHEN replay runs with the current prompt
- THEN it fails and reports that a new recording is needed

### Requirement: Spending guard

**Slice**: S7

A real run MUST be requested explicitly and MUST NOT be the default. It requires the user's approval for that run and an existing AWS budget alert, both confirmed when the run starts. Total Milestone 1 spend MUST stay within USD 5, checked before every call.

#### Scenario: Run not approved

- GIVEN a real run without the approval or budget alert confirmation
- WHEN it starts
- THEN it stops before any model call

#### Scenario: Limit would be exceeded

- GIVEN USD 4.99 already spent and a next call that could cost USD 0.02
- WHEN that call is about to be made
- THEN the run stops without making it
- AND the recordings already made are kept

### Requirement: No personal data in logs

**Slice**: S4 onward, including the command line

Logs and error messages MUST contain only identifiers of documents, counts and exception types, even for synthetic data.

#### Scenario: Processing fails

- GIVEN a receipt for `ZUQX850230AB4` whose processing raises an error
- WHEN the error is logged
- THEN the log has the document id and exception type
- AND it has no name, RFC, CURP, amount or source text
