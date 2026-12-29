# github-bots

Shared workflow for the `/codex` and `/claude` commands in issues and pull
requests of BMWfan's repositories. The agents run on a private server. This
repository contains no credentials and does nothing on its own.

A repository uses it with this file, `.github/workflows/issue-commands.yml`:

```yaml
name: Owner issue commands
on:
  issues:
    types: [opened]
  issue_comment:
    types: [created]
  workflow_dispatch:

permissions: {}

jobs:
  command:
    permissions:
      contents: write
      issues: write
      pull-requests: write
    uses: BMWfan/github-bots/.github/workflows/issue-commands.yml@main
```

Changes on `main` apply to all repositories immediately. Only the owner can
start a run, and the server checks every event again. Changes by an agent
always arrive as a draft pull request. The owner decides about CI and merges.

A repository that offers only one agent here adds `with: {agents: codex}`.
