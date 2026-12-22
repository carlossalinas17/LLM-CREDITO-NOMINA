# Claude Code — LLM-CREDITO-NOMINA

See @AGENTS.md for the goal, the architecture, the hard rules and the
milestones. Do not duplicate any of it here.

## Claude-specific notes

- **Memory scope**: memory tools resolve the project by git root, so this
  repository is its own memory project. Do not read from or save to the
  memory of any other project while working here.
- **Commits**: commit and push only when asked. If a push is rejected, stop
  and report.
- **Cloud spend**: ask before any command that creates billable AWS
  resources or runs the evaluation against the real Bedrock or Textract
  adapters. Tests with fakes need no confirmation.
- **Scope**: when a task grows, propose the cut instead of extending the
  scope.
- **Local notes**: `CLAUDE.local.md`, when present, holds notes that are not
  published. It is git-ignored.
