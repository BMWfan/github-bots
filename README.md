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

If a command fails or loses the server before it has a result, the workflow
says so in the issue. Post the command again as a new comment; re-running the
workflow does nothing. An offline runner cannot report itself.

A repository that offers only one agent here adds `with: {agents: codex}`.

## Owner comments through ChatGPT

Repositories using this workflow can also accept a new issue or PR comment
from the owner through the GitHub App `chatgpt-codex-connector` (ID `1144995`).
Start the comment with `/codex` or `/claude`, followed by a space and the task.
The caller's agent selection still applies. The exception excludes mentions,
edited comments, issue creation, other apps and other accounts. Direct owner
commands keep their existing behavior.

The trust boundary is the GitHub owner account and app, across sessions.
The server must independently check the app identity and command against the
GitHub comment before accepting it. Existing repository, actor, author,
freshness, replay and PR checks still apply. Only registered repositories
using the shared workflow are eligible. No merge or release is authorized.
