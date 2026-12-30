# Rules for coding agents

Changes on `main` apply to all repositories that call the shared workflow, at
once. Work on a branch and open a draft pull request. The owner decides about
every merge, with one exception.

## Dependabot updates (owner-approved, 2026-12-30)

The owner authorized unattended merges of Dependabot pull requests. All of
these conditions must hold:

- `dependabot[bot]` opened the pull request, and its branch holds only
  Dependabot's commits and merges of the default branch.
- It is a patch or minor update.
- It does not change `.github/workflows/issue-commands.yml`. Every repository
  runs that file, so the owner decides about it.
- Every check on the current head finished without a failure, and at least one
  successful check exercises the changed files. A skipped check proves nothing.

Merge exactly the checked head commit. Anything else, and every major update,
goes to the owner with a recommendation.
