# Demo Deploy Specification

## Purpose

Publish the public mode of `demo-app` at a URL, at a cost of about zero, without credentials in the project and without claiming more than what was really deployed.

**Time box**: S5 is after the cut line. S5a (image) needs no AWS. S5b (Lambda) starts only when its gate is met. When a slice or path is not taken, a dated amendment of this file removes its requirements before verify and names the gate decision. `Paths and gates` and `True claims` always apply.

**Checks**: a scenario marked `(manual)` is checked by a person, mostly in the AWS or GitHub console, with the result written in the verify report. All the others are automated and need no AWS account.

## Requirements

### Requirement: Contents of the public package

**Slice**: S5a; also the zip, if that path is taken

The package MUST contain what the public mode needs to answer every listed item: the app, its page, the policy, the vectors, the published recordings and the generated samples.

It MUST NOT contain a credential, an `.env` file, local notes, the repository history, the evaluation code, the SDK of an LLM or cloud provider, or the embedding model and its runtime. It MUST always run in public mode.

#### Scenario: Excluded contents

- GIVEN the built package
- WHEN its files and installed packages are listed
- THEN none of the excluded contents is there

#### Scenario: No credential

- GIVEN the tracked files of the repository and the files of the package
- WHEN they are searched for the key formats of AWS and Anthropic
- THEN there is no match

#### Scenario: Mode cannot be widened by a key

- GIVEN the package started with an API key in its environment
- WHEN a PDF is uploaded
- THEN it is refused, and no real call is made

### Requirement: Package proven without AWS

**Slice**: S5a

The CI workflow MUST build the image and test it as a running container, without AWS credentials. The container MUST work without outbound network access and with a file system that is read-only except for the temporary directory. The size of the image MUST be reported.

#### Scenario: Container in CI

- GIVEN the image built in CI and started with those restrictions
- WHEN the health check, every sample and every listed question are requested
- THEN the health check passes and every result is marked as recorded

#### Scenario: Image that cannot answer

- GIVEN an image without the generated samples
- WHEN CI tests it
- THEN the workflow fails

### Requirement: Health check

**Slice**: S5a

The health check MUST succeed only when the policy, the vectors, the recordings and the samples were loaded and are valid. It MUST return the mode and the commit of the package, and nothing about the environment. It proves that this version can answer from its own data, not that a real model works.

#### Scenario: Valid data

- GIVEN a package built from a known commit
- WHEN the health check is requested
- THEN it succeeds, with public mode and that commit

#### Scenario: Damaged data

- GIVEN a package whose recordings cannot be parsed
- WHEN it starts and the health check is requested
- THEN the health check does not succeed

### Requirement: Limited public endpoint

**Slice**: S5b

The deployment definition MUST be in the repository. It MUST publish the function only through an HTTP API with explicit rate and burst limits, and not through a function URL. It MUST set a retention period for the logs, and MUST NOT contain a credential, an account number or an API key setting. It MUST NOT create storage for uploads or results (no S3 bucket), a database or Textract permissions.

#### Scenario: Deployment definition

- GIVEN the committed deployment definition
- WHEN it is checked
- THEN it has the rate limit, the burst limit and the log retention
- AND it has no function URL, credential, account number, S3 bucket, DynamoDB table or Textract permission

### Requirement: Least-privilege roles

**Slice**: S5b

The deploy MUST use short-lived credentials through OIDC, with no AWS key stored in GitHub. The roles and the policy of the image repository MUST allow only this:

| Role or policy | May | Assumed or used by |
|---|---|---|
| Deploy | Publish an image to the one repository, update the code of the one function, read the state of both | The deploy workflow of this repository, in one protected environment |
| Function | Write its own logs | Lambda |
| Image repository policy | Pull the image for the one function | The Lambda service |

A wildcard resource MUST appear only for an action that AWS cannot limit to a resource, with a comment that says so. No role may change IAM, create or delete resources, or use a wildcard action, with one exception: the function role may create log streams inside its own log group, and nothing else. If the zip path is taken, the deploy role MUST lose the image permissions.

#### Scenario: Role permissions

- GIVEN the roles and the image repository policy in the deployment definition
- WHEN their actions, resources and trust conditions are compared with the table
- THEN there is no other permission, and no other repository or environment is trusted

#### Scenario: Workflow outside the protected environment (manual)

- GIVEN the deployed roles
- WHEN a workflow run without the protected environment asks for the deploy role
- THEN AWS denies it

#### Scenario: No stored key (manual)

- GIVEN the secrets and variables of the GitHub repository and its environments
- WHEN they are listed
- THEN none is an AWS or Anthropic key

### Requirement: Cost guard before any resource

**Slice**: S5b

An AWS budget alert of USD 3 a month, with the user's own address as recipient, MUST exist before any other AWS resource of this project is created. It is applied from `infra/budget.yaml` on 2026-12-31. The budget covers the whole account (amended 2026-12-30: the account already spends about USD 1.20 a month on resources that are not of this project, so an alert at USD 1 would not be about the demo). The address MUST be a parameter and MUST NOT be committed. The creation of resources needs the user's approval at that time. Resources that the published path does not use MUST be deleted.

#### Scenario: Alert first (manual)

- GIVEN the AWS account before the deployment
- WHEN the user is asked to approve the creation of the resources
- THEN the budget alert already exists, with the user's own address as recipient, and its date is recorded

#### Scenario: Abandoned path (manual)

- GIVEN AWS resources created for a path that was not published
- WHEN the next path is chosen
- THEN those resources, stored images included, are deleted, and the user confirms it in the console

### Requirement: Verified deployment

**Slice**: S5b

The deploy workflow MUST be separate from CI. It MUST succeed only when the public URL answers the health check with the commit that was deployed, and returns one sample and one listed question. The first run of a new deployment MAY stop, as failed, after it publishes the image, because the function cannot exist before its image. The cold start and the image size MUST be measured and published as measured, with their date.

The workflow MUST start by hand and on a push to `release/**`. The first deploy comes from `release/0.3.0`, cut on 2027-01-02. This assumes that a push runs the workflow file of the pushed branch, which the first run proves. If it does not, the user chooses one of the alternatives in the design.

#### Scenario: Another version answers

- GIVEN a public URL whose health check returns a commit other than the deployed one
- WHEN the deployment is verified
- THEN the verification fails

#### Scenario: Public URL (manual)

- GIVEN a successful deployment
- WHEN the URL is opened from another network, and an upload is sent directly to its API
- THEN the page shows a recorded result, and the upload is refused

#### Scenario: Measurements (manual)

- GIVEN the deployed function without recent requests
- WHEN the first request is made
- THEN its duration and the image size are recorded in the README with the date

### Requirement: Paths and gates

**Slice**: S5

The paths MUST be tried in this order: container image, zip, GitHub Pages. Each gate MUST be decided by its date, in the author's local time, and recorded in the change folder with its reason:

| By | Condition | Otherwise |
|---|---|---|
| End of 2026-12-31 | Sign-in, payment method and budget alert confirmed in the AWS account | GitHub Pages |
| 2027-01-02, 14:00 | The container answers through its public URL | Zip only when the cause is established by then as the image or its registry; otherwise GitHub Pages |
| 2027-01-02, 18:00 | Any AWS path answers through its public URL | GitHub Pages |

The zip is a new function with a new URL, not a change of the deployed one. It MUST meet the requirements of this file for the package, the health check, the endpoint, the roles, the cost guard and the verification. No path may weaken the public mode.

#### Scenario: Gate not met (manual)

- GIVEN a gate whose condition is not met at its date
- WHEN the date passes
- THEN the work on that path stops, and the record has the date, the cause and the next path

#### Scenario: AWS not available

- GIVEN a change without S5b
- WHEN CI runs
- THEN it passes, and S1 to S4 work without any AWS resource

### Requirement: Static fallback

**Slice**: S5', only if that path is taken

GitHub Pages MUST publish the same page with the results of the listed items, computed by the same code when the site is built. The page MUST say that they were computed on that date and that nothing runs on a server. It MUST have no upload or free text.

#### Scenario: Same results

- GIVEN the static site and the app in public mode, built from the same commit
- WHEN the results of every listed item are compared
- THEN they are equal

#### Scenario: Label of the static site

- GIVEN the static site
- WHEN its page is loaded
- THEN it has the build date and the notice that the results were computed when it was published
- AND it does not say that the rules run on each request

### Requirement: True claims

**Slice**: Release

The README, `AGENTS.md`, the portfolio page and the video MUST say what was really published: container, zip, static site or none. They MUST NOT say that the demo is deployed on AWS unless the public AWS URL passed its verification. They MUST name Textract, scans, S3 and DynamoDB as next steps, not as built, and say that the public demo replays recorded replies.

#### Scenario: S5 does not ship

- GIVEN a release without a verified AWS URL
- WHEN the README and `AGENTS.md` are checked
- THEN neither says that the demo is deployed on AWS, and the README names the deployment as a next step

#### Scenario: Cut services

- GIVEN the README of the release
- WHEN its next steps are read
- THEN Textract, scans, S3 and DynamoDB are there, and no other part says that they are built

#### Scenario: Material outside the repository (manual)

- GIVEN the portfolio page and the video
- WHEN they are compared with the published path
- THEN they make no claim that the README does not make
