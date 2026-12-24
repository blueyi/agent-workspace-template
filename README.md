# agent-workspace-template

A template for the working directory from which you run several coding agents. Rules, plans, handoffs, parallel isolation and merge checks are already set up. It works with tools that read `AGENTS.md`, such as Claude Code, Codex and Antigravity.

## Structure

```
<workspace>/              <- created from this template; one repository
|-- AGENTS.md  plans/  .agent/  ws      rules, plans, handoffs, tools
|-- repos.list                          project registry
`-- projects/
    |-- app/              <- separate repository with its own GitHub repository
    `-- lib/              <- separate repository with its own GitHub repository
```

The workspace contains no project code, only the addresses of the project repositories. On a new machine, `./ws sync` clones them all.

## Create a workspace

This is a GitHub **template repository**; do not fork it. GitHub does not let you fork your own repository into the same account, and a fork carries the template's whole history.

```bash
gh repo create <workspace> --private --template blueyi/agent-workspace-template --clone
cd <workspace>
./ws init <workspace>     # optional second argument: session name, default is the host name
git add -A && git commit -m "Initialise workspace" && git push

./ws new <project>        # create projects/<project>/ and a private GitHub repository of the same name
./ws add <url>            # or attach an existing repository
./ws handoff              # push the project registry
```

Then:

1. Fill in the "This workspace" section of `AGENTS.md`.
2. Make "fill in `AGENTS.md` and `ci/check.sh`" the first task of every new project. Its checks and CI fail on purpose until that is done.

By default `./ws new` creates the repository in the GitHub account or organisation that owns the workspace. To use another owner or name, pass `<owner>/<repo>` as the second argument.

When the template improves, run `./ws upgrade` in a workspace to pull the changes. It updates only tools and shared rules, never plans, handoff notes, decisions or project repositories.

## Daily use

| When | Command |
|---|---|
| Starting work | `./ws sync` |
| New task | `./ws plan new <topic>`, confirm, then `./ws task new <project> <task>` |
| Checking | `./ws check <project> <task>` |
| Merging | `./ws ship <project> <task> <title> <body-file>`; if not T0, `./ws merge <project> <pr>` after approval |
| Finishing | `./ws task done <project> <task>`, `./ws handoff "message"` |

In Claude Code you can also use `/start`, `/plan-first`, `/handoff` and `/retro`.

## Contents

| Location | Contents |
|---|---|
| `AGENTS.md` | Rules; the part between the template markers is maintained by the template |
| `.agent/` | Handoff notes, decisions, flaky-failure log, retired values, T0 paths |
| `plans/` | Plans and their checklists |
| `projects/` | Separate project repositories, not part of the workspace's Git history |
| `repos.list` | Project registry: names and repository addresses |
| `tools/workspace/templates/project/` | Skeleton that `./ws new` uses for new projects |
| `docs/agent-practices.md` | Which habits were kept or changed, and what enforces them |
| `docs/workflow.md` | Workflow details, how to split projects, useful prompts |
