---
name: handoff
description: Hand off. Update plan statuses and the handoff note and push them, so that another session, tool or machine can take over. Use when the user asks for a handoff, is switching models, or a task is being paused, in any language.
---
1. Stop new development. Commit and push unfinished code in each project to its task branch (`./ws status` shows what is left). If it does not build, note the file, line and error.
2. Update the plans involved: item statuses, PR numbers and verification results.
3. Rewrite this session's handoff note; do not append to it:
   - the progress card has at most 8 lines and describes only the current state;
   - the next step names a specific command or file;
   - keep only landmines that still apply; move history to `.agent/archive/`.
4. Put work for other sessions in `.agent/HANDOFF.md` and delete requests that are done.
5. Run `./ws task done <project> <task>` for merged tasks and stop any background processes you started.
6. Run `./ws handoff "<message>"`. Confirm that the workspace and every project's task branches are pushed, then tell the user what to say first in the new session.
