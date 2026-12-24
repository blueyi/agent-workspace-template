---
name: start
description: Start work. Sync the workspace, read the handoff notes and open plans, then report the current state and a suggested next step. Use when the user says "ws sync", "start" or "continue from the handoff", in any language.
---
1. Run `./ws sync`. If it fails, fix that first; do not develop on a stale base.
2. Read `.agent/HANDOFF.md`, this session's handoff note (named by `name` in `.ws.local`, or the host name), `.agent/DECISIONS.md` and the open plans.
3. Read `projects/<project>/AGENTS.md` for the projects involved. Use `./ws status` to compare the handoff note with reality: branches, uncommitted changes, open PRs and worktrees to clean up. Git is right; correct any mismatch now.
4. Report in a few sentences: the current state, requests for this session, and a suggested next step.
5. If the user has named a task, or the handoff has a clear and confirmed next step, start on it. Otherwise wait for the user to choose.
