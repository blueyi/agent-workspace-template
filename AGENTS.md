# {{PROJECT}}: rules for agents

`AGENTS.md` is the only source of rules. `CLAUDE.md` is a symlink to it.

This repository is the agents' **working directory**. It holds only rules, plans, handoff notes and tools. All code lives in `projects/<project>/`, where each project is a separate Git repository with its own GitHub repository. Read a project's own `AGENTS.md` before changing it.

## This workspace

<!-- Maintained by the workspace; ws upgrade never touches this section -->
- **Projects**: listed in `repos.list`; what each one is for:
- **Goal and users**: (one sentence: who it is for and what problem it solves)
- **Out of scope**: (product boundaries)
- **Stack and toolchain**:
- **Environments**: (which are production; which commands are read-only and safe to run)
- **Credentials directory**: `~/.config/<project>/` (mode 0600)
- **Language**: reply in the user's language; write files, code comments, commit messages and command output in English

<!-- template:begin Maintained by the template. Propose changes there; ./ws upgrade overwrites this block -->
## 1. Starting work

1. Run `./ws sync` before every task, not just at the start of a session.
2. Read `.agent/HANDOFF.md`, this session's `.agent/handoff/<session>.md`, `.agent/DECISIONS.md` and the relevant files in `plans/`.
3. Create a separate worktree with `./ws task new <project> <task>` and change code in `.worktrees/<project>/<task>/`. Keep `projects/<project>/` on a clean trunk. Never use `git stash`.
4. Start a new project with `./ws new <project>`, which creates a private GitHub repository. Attach an existing one with `./ws add`. Never commit project code to the workspace or write code in its root. Have the user confirm the name and owner before creating a repository.

## 2. What to just do, and what to confirm first

**Just do it, without asking "shall I start?"**: items in a confirmed plan, routine development and testing, read-only checks, and merging PRs with `./ws ship`. Keep going until the acceptance criteria are met. Stop only for the cases below or when something external blocks you.

**Confirm first**:
1. Anything irreversible, anything that affects production or external systems, and anything that needs sudo, credentials or money;
2. Unclear ownership of a requirement, or changes to user experience, public interfaces or command-line options;
3. Designs with several viable routes where a wrong choice is expensive, including repository structure, domains, versioning and data storage.

When asking, give your recommendation and why, what happens if we do nothing, what is affected, and how to roll back. Do not just list commands. If the user's choice triggers an action of type 1, repeat back what they chose first, in case it was a misclick.

Do not change the user's existing accounts, passwords or logins. Do not use the user's own account to approve things on their behalf.

## 3. Plans

- Write a plan first for changes that span modules, have several routes or affect the user experience. Search `plans/` and extend a related plan if there is one; otherwise run `./ws plan new <topic>`.
- Propose the proper solution by default. Do not recommend a weaker one to save effort. If a temporary fix is needed, say when it will be removed.
- Every plan needs **acceptance criteria**: who does what, from which entry point, and how it is proven. Decisions that are hard to reverse also need a **reconsider when** condition. When changing direction, list the old values to clean up and add them to `.agent/banned-literals.txt`.
- After confirmation, fill in `## Checklist` before developing. Update the status and PR number as soon as each item is done. Do not write effort estimates or dates.
- Keep the plan and the conversation in step: when a discussion changes a conclusion, change the file too.
- Record trade-offs the user has confirmed with `./ws adr <title>`.

## 4. Development

- One task changes one project. Split work across projects into one PR per project, write the merge order in the plan, and keep every intermediate state working.
- Change only the lines the task needs; no incidental refactoring or formatting. Keep PRs small and stack at most 2 branches.
- Find the root cause of a defect, **search for similar problems and fix them together**, and add a test or check that would have caught it.
- Confirm new dependencies first and commit the lock file with them. Avoid licences such as GPL, AGPL, SSPL and BUSL.
- Do not remove code marked `INVARIANT:` or `WORKAROUND:` until you know why it is there.
- Mechanical, independent batch work with an acceptance command can go to `fast-coder`. Keep design and cross-module changes in the main session, which must read everything a subagent writes before delivering it.
- User documentation describes the current state only, not the design process or history.

## 5. Verification and merging

- "Passing" is defined only by each repository's `ci/check.sh`; run it with `./ws check <project> <task>`. Never pipe a check command.
- Verify along the real user's path: real entry point, real domain, ordinary permissions. Do not bypass DNS, login or permissions.
- Before merging, have an independent reviewer read the full diff (the `reviewer` subagent, preferably on a different model or tool) and address every comment.
- Merge with `./ws ship <project> <task> <title> <body-file>`. In every repository it merges by itself once CI is green; no approval is needed. Merge only through `./ws ship` or `./ws merge`, never around a failing or missing check. If the user asks to look at a change first, add `--no-merge`.
- Record failures that pass on a rerun in `.agent/FLAKY.md`. The second time one appears, find the root cause or quarantine it.
- Report honestly: give evidence for each acceptance criterion, and say plainly what was not done, not verified or failed.
- After merging, clean up with `./ws task done <project> <task>` and stop any background processes you started.

## 6. Credentials and privacy

- Keep credentials in the credentials directory only, never in commits, PRs, conversations, logs or handoff notes; refer to them there by file name. Scripts that handle credentials print only the exception type on failure.
- Do not commit personal information (names, email addresses, accounts), except Git author metadata.
- Do not add AI attribution to commit messages or PRs.

## 7. Handing off

When the user asks for a handoff, a task is paused, or the context is nearly full:
1. Commit and push unfinished code in each project to its task branch. If it does not build, note the project, file and line;
2. Update this session's handoff note with the current state, the immediate next step and landmines that still apply, without history. Edit only your own note; put requests for other sessions in `.agent/HANDOFF.md`;
3. Run `./ws handoff "message"`. It pushes only the workspace, not project code.

Plan checklists and handoff notes are the record of task status. A tool's private memory is not.

## 8. Keeping the rules few

When a problem happens a second time, turn it into a check; add a rule only if a check is not possible. Before adding a rule, see whether an existing one can be changed. Details are in `docs/workflow.md`, and the reason for each rule is in `docs/agent-practices.md`.
<!-- template:end -->
