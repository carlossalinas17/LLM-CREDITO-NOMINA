# Apply Progress: m3-api-deploy

Mode: Strict TDD. Delivery: one pull request per slice into `develop`; each slice branch is cut from the updated `develop`. Budget: 400 changed production lines per pull request, counted as "Conventions" of `tasks.md` defines.

## Status by slice

| Slice | Tasks done | Open | Branch |
|---|---|---|---|
| S5-0 | 0.1 to 0.4 | 0.5, 0.6 (user): commit and PR, merge. 0.7, 0.8 (user): budget stack and gate 1, by the end of 2026-12-31 | `feat/m3-api-deploy-planning` (over `ecb9396`), not committed |
| S1 to S5b, release | None | All | Not started |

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
