# Gates: m3-api-deploy

Record of the requirement "Paths and gates" of `specs/demo-deploy/spec.md`. The paths are tried in this order: container image, zip, GitHub Pages. Each gate is decided by its date, in the author's local time. An empty field means that the gate is not decided yet.

**Published path**: not decided

## Gate 1: AWS account ready

- **By**: end of 2026-12-31
- **Condition**: sign-in, payment method and budget alert confirmed in the AWS account
- **If not met**: GitHub Pages

| Field | Record |
|---|---|
| Date | |
| Local time | |
| Result | |
| Reason | |
| Next path | |

## Gate 2: container answers

- **By**: 2027-01-01, 17:00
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

- **By**: end of 2027-01-01
- **Condition**: any AWS path answers through its public URL
- **If not met**: GitHub Pages

| Field | Record |
|---|---|
| Date | |
| Local time | |
| Result | |
| Reason | |
| Next path | |
