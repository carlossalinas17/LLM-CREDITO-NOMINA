# Apply Progress: m3-api-deploy

Mode: Strict TDD. Delivery: one pull request per slice into `develop`; each slice branch is cut from the updated `develop`. Budget: 400 changed production lines per pull request, counted as "Conventions" of `tasks.md` defines.

## Status by slice

| Slice | Tasks done | Open | Branch |
|---|---|---|---|
| S5-0 | 0.1 to 0.4 | 0.5, 0.6 (user): commit and PR, merge. 0.7, 0.8 (user): budget stack and gate 1, by the end of 2026-12-31 | `feat/m3-api-deploy-planning` (over `ecb9396`), not committed |
| S1 | 1.1 to 1.10 | 1.11 (user): commit and PR, review, squash-merge | `feat/s1-composition-root` (over `d3f180c`, the planning PR #35 in `develop`), not committed |
| S2a to S5b, release | None | All | Not started |

## S5-0: TDD Cycle Evidence

Baseline before any change: 1263 passed, 100% coverage of `app/core` (reported at launch, not run again).

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 0.1, 0.2 | `tests/unit/infra/test_budget_template.py` | Unit | N/A (new) | `6 errors in 0.77s`: `FileNotFoundError` on `infra/budget.yaml` | `6 passed in 0.08s` | 10 temporary changes of the template, each one caught, then restored: amount, currency, period, budget type, forecast instead of actual (with `ACTUAL` left in a comment), threshold, address written in the file, default address, a second resource, a 12-digit number | None needed |
| 0.3 | None | N/A | N/A (new) | Not applicable: a document with no behavior; compared with the table of "Paths and gates" | N/A | N/A | N/A |
| 0.4 | All | All | N/A | N/A | 1269 passed | N/A | N/A |

6 unit tests added. No mocks.

## S5-0: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/infra --no-cov -q`: exit 0, 6 passed |
| Runtime harness | N/A here: the only runtime is CloudFormation, and creating the stack is task 0.7 (user). The file was parsed once with PyYAML, outside the project environment, and has the expected structure. AWS has not validated it |
| Rollback boundary | Delete `infra/budget.yaml`, `tests/unit/infra/` and `gates.md`. Nothing else depends on them |

## S5-0: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 25 packages checked |
| `uv run ruff format --check .` | Exit 0, 143 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 143 source files |
| `uv run pytest` | Exit 0, 1269 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, 30 receipts and 20 questions, `README.md` up to date |

## S5-0: Size

`infra/budget.yaml` 28 lines and `gates.md` 47: 75 lines, over the forecast of about 30. The four ticked boxes of `tasks.md` and this record are not in that number, nor are the planning documents already committed in `ecb9396`.

## S5-0: Decisions and open points

- The design does not give a threshold. The template uses 100% of the budget, `GREATER_THAN`: the alert is sent when the actual cost of the month passes USD 1.
- AWS Budgets subtracts credits from the cost by default. If the account has promotional credits, the alert stays silent until they run out. Check it in the console in task 0.7. Setting `CostTypes.IncludeCredit: false` would change that; it is not in the design, so it was not added.

## S1: TDD Cycle Evidence

Baseline before any change (1.1): the whole gate passed on `d3f180c`, 1269 passed and 100% coverage of `app/core`. The results block had SHA-256 `9e0f36e57dc5...`, the same as at `7b735c8`, and `git diff --stat 7b735c8 HEAD -- data/synthetic/recordings README.md` was empty.

| Task | Test file | Layer | Safety net | RED | GREEN | TRIANGULATE | REFACTOR |
|---|---|---|---|---|---|---|---|
| 1.2 | `tests/architecture/test_app_imports.py` | Architecture | N/A (new) | `1 failed, 6 passed`: `app/composition.py` did not exist. After the bare `git mv`, `1 failed, 6 passed` again, because it imported `eval.policy_questions` | 7 passed | 5 canary imports and 1 accepted source; an `eval` import added to the module was caught | None needed |
| 1.3 to 1.5 | `tests/unit/test_composition.py` | Unit | 1269 passed | `ImportError: cannot import name 'composition' from 'app'` | `47 passed in 0.98s`, with the architecture tests | A clean receipt with a loan and an altered one; both bare builders with a stub client; a provider without a writer. Temporary changes caught: no rules, guard ignored, wrong data directory | Docstring shortened |
| 1.6 | `tests/unit/test_labels.py` | Unit | `test_table.py` green | `ModuleNotFoundError: No module named 'app.labels'` | `72 passed`, with the table and architecture tests | A missing label and a repeated one were caught | Docstring made exact |
| 1.7 | The five files of the task | Unit | 1269 passed | `18 failed, 499 passed` with the old patch targets, because the patch no longer reached the builder | `564 passed` | N/A: only targets changed, no assertion | None needed |
| 1.8, 1.9 | `tests/unit/evaluation/test_readme_statements.py` | Unit | 12 passed | `2 failed, 19 passed`: S3 and DynamoDB were not next steps | `21 passed in 0.46s` | 4 false claims that the checker must find and 1 denial it must accept; a false claim written in the README was caught | None needed |

48 tests added: 7 architecture, 30 composition, 2 labels, 9 README. The only stand-ins are the stub client and the fake extractor that existed. Every temporary change was restored.

## S1: Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused tests | `uv run pytest tests/unit/evaluation tests/integration tests/contract tests/architecture tests/unit/test_composition.py --no-cov -q`: exit 0, 564 passed, 17 deselected (before the labels and the README tests, which ran on their own) |
| Runtime harness | `uv run python -m eval run --check`: exit 0, 30 receipts and 20 questions, `README.md` up to date |
| Rollback boundary | `app/composition.py`, `app/labels.py`, `eval/wiring.py`, the edits of `app/settings.py`, `eval/corpus/build.py`, `eval/policy_questions.py`, `eval/runner.py` and `eval/table.py`, the patch targets and the new tests; the three documents can be reverted apart, with the README tests |

## S1: GATE, 2026-12-30

| Command | Result |
|---|---|
| `uv sync --locked` | Exit 0, 25 packages checked |
| `uv run ruff format --check .` | Exit 0, 148 files already formatted |
| `uv run ruff check .` | Exit 0, all checks passed |
| `uv run mypy` | Exit 0, no issues in 148 source files |
| `uv run pytest` | Exit 0, 1317 passed, 17 deselected, `app/core` coverage 100.00% |
| `uv run python -m eval run --check` | Exit 0, `README.md` up to date |
| `git diff --stat 7b735c8 -- data/synthetic/recordings` | Empty; the four files have the same blob ids as at `7b735c8` |
| Results block of `README.md` | `cmp` with the block at `7b735c8`: identical, after the line endings of the Windows checkout are normalized |

## S1: Size

292 changed production lines with the rule of `tasks.md`, over the forecast of 230-280 and under 400:

- 233 of code: 87 edited lines in the renamed `app/composition.py`, 82 in the new thin `eval/wiring.py`, 64 in the other six files;
- 59 of documents: 42 in `AGENTS.md`, 11 in `README.md`, 6 in `openspec/config.yaml`.

**The rename is not shown by a plain diff.** `eval/wiring.py` still exists, so `git diff -M`, and with it the pull request, shows 576 changed lines (324 added, 252 deleted). The rationale of D1, that a rename shows only the changed lines, does not hold here. `git diff -C` shows the module as a copy with its 87 edited lines (439 in total).

## S1: Decisions and open points

- `eval/wiring.py` keeps one `import ... as ...` line per moved name, because ruff puts each one in its own statement.
- A test that replaces a moved builder has to patch `app.composition`: patching the re-export in `eval.wiring` has no effect. The docstring of `eval/wiring.py` says so.
- The README checker takes any "no" in a sentence as a denial, so a person still reads those sentences.
- The Milestone 3 row of `AGENTS.md` still says "API and Textract, deployed on AWS": its amendment belongs to the release.
- The layout of `AGENTS.md` does not list `app/composition.py` or `app/labels.py`: no S1 row of the proposal covers it.
