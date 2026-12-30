# Archive Report: m2-policy-rag (Milestone 2)

- **Change**: `m2-policy-rag`, policy questions with checked citations and their evaluation
- **Archived**: 2026-12-30, to `openspec/changes/archive/2026-12-30-m2-policy-rag/`
- **Artifact store**: hybrid
- **Verdict at close**: archived with the open follow-ups listed below. No CRITICAL finding.

## State at close

| Item | State | Source |
|---|---|---|
| Native status before archive | `dependencies.archive: ready`, `nextRecommended: archive`, no blocked reasons | `gentle-ai sdd-status --json --instructions m2-policy-rag` |
| Tasks | 124 of 124 checkboxes ticked, none unticked | `tasks.md` |
| Tasks without a checkbox | 3.12 (superseded by 3b2.19) and 7.1 to 7.5 (R7, not built) | `tasks.md` |
| Verification | PASS WITH WARNINGS: 0 critical, 1 warning, 5 suggestions; 24 of 24 requirements, 68 of 68 scenarios | `verify-report.md` |
| Release | Tag `v0.2.0` on `80b1bec` | git; deviations from the merge-commit rule are recorded in tasks REL.3 to REL.5 |
| Archive base | develop `7b735c8` plus the uncommitted settlement of 2026-12-30 | branch `chore/archive-m2-policy-rag` |

The settlement that travels with this archive: `tasks.md`, `specs/policy-questions/spec.md`, the new `verify-report.md` and `tests/unit/evaluation/test_readme_statements.py`. Nothing was committed or pushed by the archive phase.

## Specs synced

Both were new full specs, so each was copied byte for byte with `cp`; `gentle-ai sdd-archive-compose` applies only to a delta over an existing main spec.

| Domain | Main spec | Action | Requirements | Scenarios |
|---|---|---|---:|---:|
| `policy-questions` | `openspec/specs/policy-questions/spec.md` | Created | 14 | 38 |
| `policy-evaluation` | `openspec/specs/policy-evaluation/spec.md` | Created | 10 | 30 |

## Mechanical readback

- Each main spec against its change spec: `diff -r` empty, exit 0.
- The change folder was moved with `git mv`. A recursive snapshot taken before the move against the archived folder: `diff -r` empty, exit 0.
- This report is the only file added to the archived folder after that comparison.

## Archive contents

`proposal.md`, `exploration.md`, `specs/policy-evaluation/spec.md`, `specs/policy-questions/spec.md`, `design.md`, `tasks.md`, `verify-report.md`, `archive-report.md`.

`apply-progress.md` is not part of the archive. It is untracked, outside this worktree, and was left where it is; native status reported it as missing. Task 3b2.16 still cites it under the old change path.

## Open follow-ups

1. **Spec amendment without an explicit approval on record** (WARNING of the verify report). On 2026-12-30 the MUST on trial recordings was relaxed so that those of a dropped prompt version may be left out. The user asked for the removal of the four recordings and was told about the amendment; no sentence of the user approves it. The amended text is now in the main spec `policy-questions`.
2. **No default test for `local_files_only`** (`eval/wiring.py`, the model loader). It is what enforces that answering never downloads the model.
3. **`PolicyMalformed` is not in `_SHOWN`** (`eval/__main__.py`), so `eval run --check` does not print the repeated clause number.
4. **Stale lines in `design.md`**: the basis of `folded_words`, the arguments of `LocalEmbedder`, the packages of the `embed` group and the number of paid runs. Its open questions, and the success criteria of `proposal.md`, are still unticked. The archived files are not edited.
5. **Slice R7 not built**: the stubbed Bedrock answer writer was optional and was dropped. It adds no spec requirement.
6. **Evidence outside the repository**: tasks 3.10 and 5.17 cite pull request bodies.
7. **`apply-progress.md`**: decide whether to keep it anywhere. Per the verify report, the TDD table of R5 is only there.

## Found during archive

Milestone 1 (`m1-extraction-validation`) has not been archived: its folder is still under `openspec/changes/`, and no ref of the repository holds an archived change or a main spec before this one. The `proposal.md` of this change says so too. `openspec/specs/` therefore holds only the two Milestone 2 domains, and the seven Milestone 1 specs are not yet part of the source of truth. This archive did not touch that change.

## Traceability

Artifacts were read from the files of the change folder. Engram observations of project `llm-credito-nomina`:

| Observation | Topic | Read in full |
|---|---|---|
| #1232 | `sdd/m2-policy-rag/verify-report` | Yes; same verdict, counts and findings as the file |
| #1204 | `sdd/m2-policy-rag/state` | Yes; older than the close |
| #1203 | `sdd/m2-policy-rag/explore` | No |
| #1205 | `sdd/m2-policy-rag/proposal` | No |
| #1206 | `sdd/m2-policy-rag/spec` | No |
| #1207 | `sdd/m2-policy-rag/design` | No |
| #1208 | `sdd/m2-policy-rag/tasks` | No; a summary whose checkbox state is out of date, `tasks.md` is authoritative |
| #1209, #1223 | `sdd/m2-policy-rag/apply-progress` | No |
