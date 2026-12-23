# Branch and worktree workflow

For people and every AI agent. One task = one issue = one branch = one worktree = one pull request.

## Rules

1. Start from a GitHub issue.
2. Name branches `feature/`, `fix/`, `refactor/`, `chore/` or `docs/` + `<issue>-<short-name>`. Rename tool-generated names (`codex/...`, `claude/...`, `worktree-...`) before the first push.
3. Branch from fresh `origin/main`, not from another task branch. If you must stack, go one deep and merge the bottom first.
4. Never reuse a branch name once its pull request is merged or closed. No long-lived integration branches.
5. At most **3 active task worktrees**. Finish or park one before starting a fourth.
6. Open a **draft PR the same day** you start, with the next step written in its description.
7. Merge or close within 3 days. After 7 idle days, decide: finish, close, or archive.
8. Never commit or push to `main`.
9. Update a branch by **merging** `origin/main` into it. No rebase, so no force-push.
10. This repository is public: check for secrets and private files before every push.

## Start a task

From the repository root, in PowerShell:

```powershell
git fetch origin
git worktree add --no-track -b fix/123-short-name .claude/worktrees/fix-123-short-name origin/main
cd .claude/worktrees/fix-123-short-name
Copy-Item ..\..\..\AGENTS.md . -ErrorAction SilentlyContinue  # local, untracked agent rules
```

Set up dependencies and run the tests once to get a baseline. After the first commit:

```powershell
git push -u origin HEAD
gh pr create --draft --fill
```

One session per worktree. Do not switch the branch of a folder another session is using.

## Every day

Morning: `git fetch origin`, `git worktree list`, `git branch -vv`, then `git merge origin/main` in each worktree you will touch and run the tests.

End of day, for every worktree:

- [ ] `git status` is clean. Stage files by name, never `git add -A`.
- [ ] Every branch is pushed.
- [ ] A draft PR exists with the next step in its description.
- [ ] At most 3 task worktrees remain.

Agents commit and push only when the owner asked for it; otherwise they report what is unsaved.

## Finish or clean up

Wait for CI, then merge. Head branches are not deleted automatically in this repository.

Before removing a worktree or branch:

1. Check `git -C <worktree> status --porcelain --ignored`. Removing a worktree also deletes ignored files.
2. Note the commit ID (`git rev-parse <branch>`).
3. Agents: show the owner the exact names and wait for a yes.
4. `git worktree remove <path>`, then `git branch -d <branch>`. If `-d` refuses, stop; do not use `-D`. After a squash merge it can refuse: the owner decides.

A `[gone]` upstream does not prove the work was merged. To keep unmerged work, push it as `archive/<name>-YYYYMMDD`.

Weekly: review open PRs older than 7 days and branches with no PR, then run `git worktree prune`.
