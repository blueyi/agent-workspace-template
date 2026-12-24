---
name: retro
description: Review the rules. Clear out stale rules, decisions and handoff content, and turn recurring problems into automatic checks. Use when the user asks for a retrospective or to slim things down, in any language, or about every two weeks.
---
1. Gather evidence: recent fix commits and PRs, `.agent/FLAKY.md`, landmines, and problems the user has pointed out.
2. If a kind of problem has happened twice, prefer adding a test or a check in `ci/check.sh`. Once the check is live, delete the written rule it replaces.
3. Look for things to delete: unused process, duplicate or conflicting rules, superseded ADRs, drafts that have not moved, merged worktrees.
4. Find kinds of PR that often need approval but have never caused trouble, and suggest adding them to `.agent/t0-paths.txt` in that repository.
5. If a shared rule or tool should change, say that the change belongs in the template repository (its address is in `.agent/TEMPLATE_SOURCE`), not just this workspace: `./ws upgrade` would overwrite it.
6. List your suggestions as "delete", "turn into a check", "add" and "move to the template". Make changes after the user confirms.
