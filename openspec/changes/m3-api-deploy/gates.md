# Gates: m3-api-deploy

Record of the requirement "Paths and gates" of `specs/demo-deploy/spec.md`. The paths are tried in this order: container image, zip, GitHub Pages. Each gate is decided by its date, in the author's local time. An empty field means that the gate is not decided yet.

**Published path**: not decided

## Gate 1: AWS account ready

- **By**: end of 2026-12-31
- **Condition**: sign-in, payment method and budget alert confirmed in the AWS account
- **If not met**: GitHub Pages

| Field | Record |
|---|---|
| Date | 2026-12-30 |
| Local time | 23:15 (UTC-6) |
| Result | Met |
| Reason | The user signed in and confirmed the payment method as current. The stack `nomina-demo-budget` was created from `infra/budget.yaml` in us-east-1 (`CREATE_COMPLETE`, 2026-12-31T05:02:50Z) and updated to USD 3 a month (`UPDATE_COMPLETE`, 2026-12-31T05:13:48Z), before any other AWS resource of this project. The amount was raised from USD 1 because the account had already spent USD 1.19 in December 2026 on resources that are not of this project (Spec issue 11 of `design.md`) |
| Next path | Container image |

**Alert checked before the first deploy resource** (task FD.3): on 2027-01-02 (UTC-6) the stack `nomina-demo-budget` was `UPDATE_COMPLETE` when the stack `nomina-demo-bootstrap` was created in us-east-1 (`CREATE_COMPLETE`).

## Gate 2: container answers

- **By**: 2027-01-02, 14:00
- **Date moved**: by amendment 12, on 2027-01-01, from 2027-01-01, 17:00
- **Condition**: the container answers through its public URL
- **If not met**: zip, only when the cause is established by then as the image or its registry; otherwise GitHub Pages

| Field | Record |
|---|---|
| Date | |
| Local time | |
| Result | |
| Reason | |
| Next path | |

## Gate 3: any AWS path answers

- **By**: 2027-01-02, 18:00
- **Date moved**: by amendment 12, on 2027-01-01, from the end of 2027-01-01
- **Condition**: any AWS path answers through its public URL
- **If not met**: GitHub Pages

| Field | Record |
|---|---|
| Date | |
| Local time | |
| Result | |
| Reason | |
| Next path | |
