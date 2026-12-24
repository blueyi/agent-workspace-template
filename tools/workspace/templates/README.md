# {{PROJECT}}

(One-sentence description)

This is the agents' working directory. It contains no project code.

## Getting started

```bash
./ws sync                         # clone or update every project and print progress
./ws task new <project> <task>    # create a separate worktree
./ws check <project> <task>       # run that project's checks
```

| Location | Contents |
|---|---|
| `projects/` | Separate project repositories, registered in `repos.list` |
| `plans/` | Plans and progress |
| `.agent/` | Handoff notes, decisions, flaky-failure log |
| `AGENTS.md` | Rules for agents |
| `docs/workflow.md` | Daily workflow |

Run `./ws help` for every command.
