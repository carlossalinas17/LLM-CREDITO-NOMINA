# Delivery Pipeline Specification

## Purpose

Every change reaches `main` through the same automated checks and the same branch flow, with no AWS credentials involved.

## Requirements

### Requirement: Reproducible toolchain

**Slice**: S1

The project MUST run on Python 3.12 and MUST install its dependencies from a committed uv lock file.

#### Scenario: Clean install

- GIVEN a clean checkout with uv available
- WHEN dependencies are installed in locked mode
- THEN the environment uses Python 3.12 and the locked versions

#### Scenario: Lock file out of date

- GIVEN a dependency declared in the manifest but missing from the lock file
- WHEN dependencies are installed in locked mode
- THEN the installation fails

### Requirement: Quality gates

**Slice**: S1

CI MUST fail when any of these checks fails:

| Check | Passing condition |
|---|---|
| ruff lint | No findings |
| ruff format | No file needs reformatting |
| mypy | No type errors |
| pytest | All tests pass |
| Coverage of `app/core` | At least 90% |

#### Scenario: All checks pass

- GIVEN a change that meets every passing condition
- WHEN CI runs
- THEN the workflow succeeds

#### Scenario: Coverage below the gate

- GIVEN all tests pass and `app/core` coverage is 89%
- WHEN CI runs
- THEN the workflow fails

### Requirement: Single credential-free workflow

**Slice**: S1; the replayed evaluation joins in S8

One CI workflow MUST run on pull requests to, and pushes on, `develop` and `main`. It MUST NOT need or receive AWS credentials. From S8 it MUST include the replayed evaluation.

#### Scenario: Pull request to develop

- GIVEN a pull request from `feat/money` to `develop`
- WHEN it is opened or updated
- THEN the workflow runs every quality gate without AWS credentials

#### Scenario: Results table is stale

- GIVEN the README results table differs from the one the recordings produce
- WHEN CI runs the replayed evaluation
- THEN the workflow fails

### Requirement: Gitflow branches

**Slice**: S0 (branches and protection), S1 (automated check)

The repository MUST use `main`, `develop`, `feat/*`, `fix/*`, `release/*` and `hotfix/*`. `main` and `develop` MUST change only through pull requests with passing CI, after the bootstrap commit. Only `release/*` or `hotfix/*` MAY target `main`. Feature pull requests MUST be squashed into `develop`. Release and hotfix changes MUST also reach `develop`.

#### Scenario: Release targets main

- GIVEN a pull request from `release/0.1.0` to `main` with passing CI
- WHEN it is evaluated for merge
- THEN it can be merged

#### Scenario: Feature targets main

- GIVEN a pull request from `feat/money` to `main`
- WHEN it is evaluated for merge
- THEN it is blocked, even if every quality gate passes

### Requirement: Commit messages and release tag

**Slice**: S1 onward; the tag at the milestone release

Commits MUST follow Conventional Commits and MUST NOT carry AI attribution or co-author trailers. The Milestone 1 release MUST be tagged `v0.1.0` on `main`.

#### Scenario: Squashed feature commit

- GIVEN an approved feature pull request
- WHEN it is squashed into `develop`
- THEN the resulting message follows Conventional Commits and has no AI attribution

#### Scenario: Milestone 1 release

- GIVEN `release/0.1.0` has been merged into `main`
- WHEN the release is published
- THEN tag `v0.1.0` points to that commit on `main`
