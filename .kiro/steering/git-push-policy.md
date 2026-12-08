# Git Push and Branch Policyy

## STOP and ask the user before any of these git operations:

- `git push` (any remote, any branch)
- `git push --force` or `git push --force-with-lease`
- `git worktree add` with a new branch (`-b`)
- `git branch` (creating a new branch)
- `git checkout -b` (creating and switching to a new branch)
- Opening a pull request (via CLI, API, or any tool)
- Merging a branch into main or any protected branch
- Rebasing onto main or any protected branch
- Deleting a remote branch (`git push origin --delete`)
- Tagging and pushing a tag (`git push --tags`)

## Why

Branches and pushes on GitHub are visible to collaborators, trigger CI,
and can be hard to undo cleanly. The user wants to decide when code
leaves the local machine and when new branches appear on the remote.

## What to do instead

1. Do all local commits freely — that is safe and reversible.
2. When the work is ready to push, STOP and say:
   "Ready to push branch `<name>` to GitHub. This will create/update
   the remote branch. Shall I go ahead?"
3. Wait for explicit approval ("yes", "go ahead", "push it") before
   running any push or remote-branch command.
4. If the user says no or wants changes first, keep working locally.

## Worktrees

Creating a local worktree (`git worktree add .worktrees/<name>`) without
pushing is fine — it stays local. Only ask when a `-b <new-branch>` would
also be pushed, or when the user asks to push.

## In workflows

Workflow agents (wf-coder, backend-engineer, etc.) must follow the same
rule. No workflow step may push to a remote or create a remote branch
without an explicit go-ahead from the user in that session.
