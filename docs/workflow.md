# Workflow details

## Workspace and project repositories

The workspace is the agents' working directory. Code lives in `projects/<project>/`; each project is a separate repository with its own history, CI, PRs and permissions.

| Content | Where it goes |
|---|---|
| Code, tests, CI, user documentation, rules for one project | Project repository |
| Plans, handoff notes, decisions, retired values, rules across projects | Workspace |

- A project repository must work on its own: no references to workspace paths, and `ci/check.sh` must pass in a standalone clone.
- Split projects by what can be released and checked independently. Keep code that always changes and ships together in one repository; splitting too finely means coordinating several PRs for every change.
- `./ws new` creates private repositories. The user makes one public themselves, after checking the history for sensitive content.
- To stop maintaining a project, delete its line from `repos.list`. The user decides what happens to the local directory and the GitHub repository.

Start agents in the workspace root; otherwise the workspace's rules, skills and guards do not apply.

## A task from start to finish

1. Run `./ws sync` and check the progress cards and plans to make sure nobody is doing the same thing.
2. Make small changes directly. If section 3 of `AGENTS.md` calls for a plan, write it, wait for confirmation, then push it with `./ws handoff "Plan: ..."`.
3. Run `./ws task new <project> <task>`, then develop and commit in `.worktrees/<project>/<task>/`.
4. Get `./ws check <project> <task>` to pass, then get an independent review and address the comments.
5. Run `./ws ship <project> <task> "<title>" <body-file>`. Follow the project's `.github/pull_request_template.md` for the body and keep the file outside the repository.
6. It merges once CI is green: every job succeeded or was skipped. A cancelled job, such as one that ran out of time, stops the merge, and so does an unfinished one: rerun it or wait, then `./ws merge <project> <pr>`. If another PR was merged in the meantime, it refuses: run `git merge origin/main` in the task, then ship again.
7. Update the plan's status, then run `./ws task done <project> <task>` and `./ws handoff`.

Merging does not wait for approval in any repository, so `ci/check.sh` and the independent review are what protect the trunk. Use `./ws ship ... --no-merge` when the user wants to look first, and `./ws merge <project> <pr>` for a PR that is already open. A repository that must have human approval should require it in its GitHub branch protection; the merge then fails until it is given.

To change the workspace's own rules or tools, use `workspace` as the project name; the process is the same.

## Several machines or sessions

- The session name defaults to the host name. For long-running parallel work on one machine, clone the workspace once per session and name each with the second argument of `./ws init`, or write `name=<session>` in `.ws.local`.
- Each session edits only its own `.agent/handoff/<session>.md`, so sessions do not conflict.
- Only one session changes a given branch at a time. To take over a task on another machine, run `./ws task new` with the same names: it resumes the pushed branch.

## GitHub settings

`./ws ship` only constrains those who use it. If your GitHub plan supports it, protect `main` in every project repository: require a PR, require `check` to pass and block force pushes. Do not require PRs in the workspace repository, because `./ws handoff` pushes straight to `main`.

## macOS and Linux

The workspace CI normally runs on Linux only. After changing `ws`, scripts or tools, also run it on macOS: `gh workflow run check.yml`.

## Useful prompts

| Situation | What to say |
|---|---|
| Starting | `ws sync, read the handoff notes, tell me where things stand and what you suggest next` |
| New requirement | `Plan first: <what you want>. Acceptance: <who does what, from where>. Start after I confirm` |
| Confirming | `D1 and D3 agreed; B for D2, because .... Write the checklist, then develop` |
| Continuing | `Do items 2 to 4 of <plan>, until the smoke test passes; stop and ask if a decision is needed` |
| Reporting a problem | `<symptom and raw output>. Find the root cause, search for similar problems, add a check that catches it` |
| New project | `Create project <project>, repository <owner>/<repo>` |
| Looking first | `Open the PR for <task> but do not merge it; I want to look` |
| Finishing | `Prepare a handoff` |
| Regularly | `/retro`: which rules can be deleted and which can become checks |
