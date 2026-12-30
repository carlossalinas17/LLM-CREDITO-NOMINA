# Demo App Specification

## Purpose

An HTTP API and one page in Spanish show what the LLM read beside what the rules decided, for a payroll receipt and for a policy question. The behavior of the extraction, the rules, the capacity and the citation checks is defined by the specs of Milestones 1 and 2 and does not change here.

**Cut line**: S1 to S4. If time runs out, the live mode is cut before the page. A cut slice is recorded as a dated amendment of this file before verify.

**Checks**: a scenario marked `(manual)` is checked by a person, with the result written in the verify report. All the others are automated and run without credentials, a network call or a paid call; live scenarios use a fake provider.

## Requirements

### Requirement: Published results unchanged

**Slice**: S1

This change MUST NOT alter the results published in the README, nor any published recording.

#### Scenario: Results after the move

- GIVEN the results block and the recordings on `develop` before this change (commit 7b735c8)
- WHEN `eval run --check` runs on this change
- THEN it passes, and the block and the recordings are the same, byte by byte

### Requirement: Use and answer modes

**Slice**: S2, S3

The app MUST run in one of these modes. The server MUST enforce them, whatever the page shows:

| | Public | Local, replay | Local, live |
|---|---|---|---|
| Sample or listed question | Recorded | Recorded | Recorded |
| Upload or free text | Refused | Only when a recording exists | Real call |
| API key | Never used | Never used | From the environment |

Without explicit configuration, the mode MUST be public. The app MUST NOT start when live calls are requested in public mode. In both local modes it MUST accept connections only from the same machine.

#### Scenario: Nothing configured

- GIVEN an app started without a mode, with an API key in the environment
- WHEN a PDF is uploaded and a free text question is sent directly to the API
- THEN both are refused with a 4xx status and a message in Spanish
- AND the document is not read and no real call is made

#### Scenario: Live calls in public mode

- GIVEN a configuration that asks for public mode and live calls
- WHEN the app starts
- THEN it stops with an error before it accepts a request

#### Scenario: Local mode on another address

- GIVEN a local mode configured to listen on every network interface
- WHEN the app starts
- THEN it stops with an error before it accepts a request

### Requirement: Samples and listed questions

**Slice**: S2, S3

The API MUST list the samples and questions it offers, each with an id. The questions MUST belong to the frozen set of `policy-evaluation`. The samples MUST be synthetic corpus receipts and include at least a clean one with an existing loan, one with an altered net pay, and one that adds up but differs from its XML. Every listed item MUST have a valid recording.

#### Scenario: Every listed item has a result

- GIVEN the lists returned by the API in public mode, without credentials
- WHEN each sample and each question is requested by its id
- THEN each one returns a result marked as recorded

#### Scenario: Unknown id

- GIVEN an id that is not in the lists
- WHEN it is requested
- THEN the response is a 4xx with a message in Spanish that does not repeat the id

### Requirement: Receipt result

**Slice**: S2

For each field, the result MUST separate what the LLM read (value as printed and evidence) from what the rules decided (accepted, or in review with its reasons in Spanish). It MUST give the discount capacity, or that it is withheld and why. Amounts computed by code MUST be integer cents. A withheld capacity MUST NOT carry an amount.

#### Scenario: Clean receipt

- GIVEN the clean sample with an existing loan
- WHEN it is analyzed
- THEN every printed field has its evidence and is accepted
- AND the capacity is the integer number of cents that the rule of `discount-capacity` gives

#### Scenario: Altered net pay

- GIVEN the sample with an altered net pay
- WHEN it is analyzed
- THEN the result has the altered value as the LLM read it, and the failed arithmetic rule as the reason
- AND the capacity is withheld and has no amount

#### Scenario: Only the XML shows the difference

- GIVEN the sample that adds up but differs from its XML
- WHEN it is analyzed with its XML
- THEN the field that differs is in review because of the comparison, and the capacity is withheld

#### Scenario: Field without evidence

- GIVEN an extraction whose net pay has a value and no evidence
- WHEN the receipt is analyzed
- THEN net pay is in review with the missing evidence reason, never as accepted

### Requirement: Policy result

**Slice**: S3

The result of a question MUST be exactly one of the three outcomes of `policy-questions`, with its message. An answer MUST carry the number and text of each cited clause and the verified quote. A withheld answer MUST NOT carry the rejected text.

#### Scenario: Checked citation

- GIVEN a listed question whose recorded answer passes the checks
- WHEN it is asked
- THEN the result has the answer, and each quote is part of the clause returned with it

#### Scenario: Not in the policy and withheld are distinct

- GIVEN one question whose recorded answer is null, and another with a recording built by the test whose quote is not in its clause
- WHEN both are asked
- THEN the first is "No se encontró la respuesta en la política."
- AND the second is "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento.", without the rejected answer

### Requirement: Content without a recording

**Slice**: S2, S3

In local replay, an upload or a question without a valid recording MUST return a 4xx with a message in Spanish that says that there is no recorded reply and that the live mode is needed. It MUST NOT be shown as a review result, as "not in the policy" or as a server error, and MUST NOT cause a real call.

#### Scenario: Receipt without a recording

- GIVEN local replay and a readable synthetic PDF that was never recorded
- WHEN it is uploaded
- THEN the response is that message, with a 4xx status

#### Scenario: New question in replay

- GIVEN local replay and a question without a recording, with or without the embedding model installed
- WHEN it is asked
- THEN the response is that message, with a 4xx status

### Requirement: Input limits

**Slice**: S2, S3

An input over a limit MUST be refused with a 4xx and a message that states the limit, before any real call:

| Input | Limit |
|---|---|
| PDF | 5 MB and 5 pages |
| XML, optional | 1 MB |
| Free text question | 1 to 300 characters, at least one of them visible |
| Free text question, in live mode | Fewer than 128 tokens, as the embedding model counts them |
| Whole request to the model, in live mode | 100,000 input tokens, as estimated before the call |

The size MUST be measured on the bytes received, not on what the request declares. A request to the model over its limit MUST be refused before it is counted in the ledger, because the price is only valid up to that size. A file within the limits that is not a readable PDF, an image included, MUST go to review as `document-reading` defines, without a real call.

#### Scenario: PDF over a limit

- GIVEN a local mode, a PDF of more than 5 MB and another with 6 pages
- WHEN each one is uploaded
- THEN each response states the limit that was exceeded, and no real call is made

#### Scenario: Image instead of a PDF

- GIVEN local live mode and a PNG file of 1 MB
- WHEN it is uploaded
- THEN the result is in review with the unreadable document reason, and no real call is made

#### Scenario: Question over the limit

- GIVEN local live mode and a question of 301 characters
- WHEN it is sent
- THEN the response states the limit, and no real call is made

#### Scenario: Question too long for the embedding model

- GIVEN local live mode and a question within 300 characters that reaches the 128 tokens of the embedding model
- WHEN it is sent
- THEN the response is a 4xx whose message names that cause, and no real call is made

#### Scenario: Small PDF with too much text

- GIVEN local live mode and a PDF within 5 MB and 5 pages whose text is estimated at more than 100,000 input tokens
- WHEN it is uploaded
- THEN the response is a 4xx whose message states the limit, no real call is made, and the ledger does not change

### Requirement: No input in errors, logs or URLs

**Slice**: S2, S3

Every error body MUST contain only an error code and a fixed message in Spanish. It MUST NOT repeat any part of the input, including in the errors that the web framework generates. Logs MUST contain only ids or hashes, counts, codes and exception types. Questions MUST travel only in the request body.

#### Scenario: Invalid request with personal data

- GIVEN a question request with an invalid structure that contains the synthetic RFC `ZUQX850230AB4`
- WHEN it is sent
- THEN the response is a 4xx, and neither the body nor the logs contain the RFC

#### Scenario: Unexpected error

- GIVEN an analysis that raises an unexpected error whose message contains that RFC
- WHEN the receipt is analyzed
- THEN the response is a 500 with a generic message
- AND neither the body nor the logs contain the RFC or the text of the error

#### Scenario: Question in the URL

- GIVEN a request that sends the question in the URL and not in the body
- WHEN it is received
- THEN it is refused with a 4xx, and no log line contains the question

### Requirement: Requests leave no data behind

**Slice**: S2, S3

No uploaded file, extracted value, question or answer may remain on disk after the response. During the request, the web framework MAY keep an upload in a temporary file. A real call from the app MUST change only the spend ledger. It MUST NOT write to the published or the trial recordings.

#### Scenario: Live calls and the recordings

- GIVEN local live mode and the committed data files
- WHEN one receipt and one question are answered with a fake provider
- THEN the ledger has two more calls and every other data file is unchanged
- AND after the responses the temporary directory has no new file

### Requirement: Approved live calls

**Slice**: S3

Live mode MUST start only with the two confirmations of the paid commands: an explicit option and `NOMINA_ALLOW_SPEND=1`. One start is one paid run, so it needs the user's approval at that time. Every call MUST pass the shared limit of USD 5 before it is made.

When a real call is not possible or fails (a limit is reached; the embedding model is missing; the provider does not respond or the call fails for another reason), the response MUST be an error with a message in Spanish that tells these causes apart. It MUST NOT be an outcome, and MUST NOT be replaced by a recorded reply.

#### Scenario: One confirmation missing

- GIVEN the option for live calls without `NOMINA_ALLOW_SPEND=1`
- WHEN the app starts
- THEN it stops and names the missing confirmation, and no call is made

#### Scenario: Provider does not respond

- GIVEN live mode and a provider call that times out
- WHEN a question is asked
- THEN the response is an error, not "not in the policy" or withheld
- AND the ledger counts the call at its worst case

#### Scenario: Embedding model missing

- GIVEN live mode without the embedding model
- WHEN a new question is asked
- THEN the message names that cause, and no real call is made

### Requirement: Cap of 30 live calls

**Slice**: S3

Milestone 3 MUST NOT make more than 30 real calls, whatever they cost. This cap is separate from the money limit. Every ledger call after number 61, the last one of Milestone 2, MUST count, settled or not, from the app or from a command. The cap MUST be checked before every real call and MUST hold with simultaneous requests to the app. Two processes that write to the ledger in the same instant are not covered.

The cap also applies to the commands: `eval record` MUST stop when the ledger has 91 calls.

#### Scenario: Cap reached with money left

- GIVEN a ledger with 91 calls and less than USD 1 spent
- WHEN a new question is asked in live mode
- THEN the call is not made, the message says that the cap was reached, and the ledger still has 91 calls

#### Scenario: Two requests for the last call

- GIVEN a ledger with 90 calls and two simultaneous live requests to the app
- WHEN both are processed
- THEN exactly one call is made, and the ledger has 91 calls

#### Scenario: Call made by another command

- GIVEN an app in live mode and a ledger to which a command adds a call after the app started
- WHEN the app makes its next call
- THEN the ledger holds both calls, and both count toward the cap

### Requirement: Simultaneous requests

**Slice**: S2

Requests processed at the same time MUST give the same results as one at a time.

#### Scenario: Several receipts at once

- GIVEN the result of each sample when it is requested alone
- WHEN 20 requests for those samples are sent at the same time
- THEN every response is the result of its sample

### Requirement: Visible origin

**Slice**: S2 (API), S4 (page)

Every result MUST state whether the reply of the model is recorded or live, or that the model was not called. The page MUST show it next to the result without any action by the viewer, and MUST say that the rules run on each request even when the reply is recorded. The static site of `demo-deploy` has its own notice instead.

#### Scenario: Origin in the API

- GIVEN a sample, a live upload answered by a fake provider, and a damaged PDF
- WHEN each one is analyzed
- THEN their origins are recorded, live and not called

#### Scenario: Origin on the page (manual)

- GIVEN the page with a recorded result
- WHEN it is viewed on a desktop and on a phone
- THEN the label "Respuesta grabada" is visible beside the result
- AND a live result shows "Respuesta en vivo"

### Requirement: One page in Spanish

**Slice**: S4

One page MUST cover receipts and policy questions, with what the LLM read beside what the rules decided. It MUST state that the data is synthetic, that the policy is fictitious and that the capacity does not approve a loan. It MUST offer upload and free text only in a local mode, with a notice to use synthetic receipts only.

The page MUST only format amounts, never compute them. It MUST show text that comes from a document, a question or the model as text, never as markup.

#### Scenario: Public page

- GIVEN the app in public mode
- WHEN the page is loaded
- THEN it has the notices and the lists, and no control to upload a file or write a question

#### Scenario: Failed rule on the page (manual)

- GIVEN the sample with an altered net pay
- WHEN it is opened on the page
- THEN the value that the LLM read and the rule that failed are side by side
- AND the page says "Capacidad no calculada" with its reason, not an amount or zero

#### Scenario: Amount on the page (manual)

- GIVEN a result with a capacity of 280,000 cents
- WHEN it is shown
- THEN the page prints `$2,800.00`

#### Scenario: Markup in a value (manual)

- GIVEN a live result, from a fake provider, with the value `<img src=x onerror=alert(1)>`
- WHEN it is shown
- THEN the page prints those characters and runs nothing
