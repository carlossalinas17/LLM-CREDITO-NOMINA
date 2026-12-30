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

**Slice**: S7, S7d (Anthropic API)

The Anthropic API, Bedrock, replay and fake providers MUST be interchangeable without changing the domain. Tests and replays MUST NOT need credentials of any provider. The provider of a real run MUST be selectable when it starts; the default is the Anthropic API.

#### Scenario: Replay without credentials

- GIVEN a recorded response and no AWS credentials
- WHEN the receipt is processed in replay mode
- THEN the recorded response is used and no network call is made

#### Scenario: Same response from another provider

- GIVEN the Anthropic API and Bedrock providers, each answering with the same response text
- WHEN the same receipt is processed with each one
- THEN the accepted values and the findings are the same

#### Scenario: Provider not named

- GIVEN an approved real run that names no provider
- WHEN it starts
- THEN the calls are made through the Anthropic API

#### Scenario: Response that did not end normally

- GIVEN a response of the Anthropic API that was refused, cut by the token limit or did not match the schema
- WHEN it is processed
- THEN none of its values are accepted, its tokens are counted and the receipt goes to review

### Requirement: Recording validity

**Slice**: S7

Each recording MUST keep the response, model identifier, token counts, call latency and date. It MUST be replayed only when the model, prompt, schema and source text are the ones recorded. Otherwise replay MUST fail and MUST NOT call the real model.

#### Scenario: Prompt changed

- GIVEN a recording made with an earlier prompt
- WHEN replay runs with the current prompt
- THEN it fails and reports that a new recording is needed

### Requirement: Spending guard

**Slice**: S7, S7d (Anthropic API)

A real run MUST be requested explicitly and MUST NOT be the default. It requires the user's approval for that run, confirmed when the run starts. Total Milestone 1 spend MUST stay within USD 5 over all providers, checked before every call. A model without a known price MUST NOT be called.

Each provider also has a cap outside the project:

| Provider | External cap | Confirmed when the run starts |
|---|---|---|
| Bedrock | An existing AWS budget alert | Yes, by its name |
| Anthropic API | The prepaid credit of the account | No: AWS does not bill these calls, so a budget alert is not required, and one that is given is ignored |

#### Scenario: Run not approved

- GIVEN a real run, with either provider, without the approval
- WHEN it starts
- THEN it stops before any model call

#### Scenario: Bedrock run without a budget alert

- GIVEN an approved real run with Bedrock and no budget alert name
- WHEN it starts
- THEN it stops before any model call

#### Scenario: Approved Anthropic run without a budget alert

- GIVEN an approved real run with the Anthropic API and no budget alert name
- WHEN it starts
- THEN the calls are made, and each one is counted against the USD 5

#### Scenario: Model without a price

- GIVEN an approved real run whose model has no price
- WHEN its first call is about to be made
- THEN the run stops without making it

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
