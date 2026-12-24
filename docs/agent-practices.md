# Agent practices: what to do and what to avoid

This page gives the reason behind each rule and tool in the template. The main idea: most of the gain from coding agents comes not from agents writing code quickly, but from **turning judgement, rules and verification into files and checks**, so that agents can work for long stretches, in parallel, and hand over to each other.

There are three kinds of enforcement. A **check** blocks the mistake. A **tool** is a command that does the right thing for you. A **rule** is only written in `AGENTS.md` and relies on agents following it.

## Good practices

| Practice | Why it works | Enforced by |
|---|---|---|
| Start with `./ws sync` | Every machine and session starts from the latest base | Tool; progress is printed when a session starts |
| Keep the workspace apart from code, one repository per project | Plans and handoffs stay out of code history; projects can be released and shared separately | Tool: `./ws new`, `./ws add`; check: project code cannot be committed to the workspace |
| One set of rules in `AGENTS.md` | No need to explain again in another tool or session | Check: `CLAUDE.md` must be a symlink |
| Plan first, in `plans/` | A wrong direction is cheapest to fix while it is still a plan | Check: status line and checklist format |
| Update the checklist as you go | There is one answer to "how far along are we?" | Check: status line and checklist must agree |
| Record decisions as ADRs | Later agents do not undo earlier trade-offs | Tool: automatic numbering; check: no duplicate numbers |
| Write next steps and landmines in handoff notes | An interrupted session can be picked up without repeating mistakes | Tool: `./ws handoff` |
| Spell out what to just do and what to confirm | Avoids accidents without constant confirmation prompts | Rule |
| One worktree per task | Parallel sessions do not disturb each other | Tool: `./ws task`; check: `git stash` is blocked |
| One command for checks, PR, CI and merge | Agents cannot skip a step | Tool: `./ws ship` |
| After an incident, look for similar problems and add a check | Reminders are forgotten, checks are not | Rule; `/retro` |
| Verify along the real user's path | Avoids "the tests pass but users cannot open it" | Rule; PR template |
| Cheap model for mechanical work, a different model for review | Saves quota and reduces shared blind spots | Subagents `fast-coder` and `reviewer` |

## Common pitfalls

| Pitfall | Consequence | In this template |
|---|---|---|
| Rules and handoff notes that only grow | Every session starts by reading too much, with the key points buried | Check: `AGENTS.md` at most 150 lines, handoff notes 80, progress cards 8 |
| Too many directions open at once | Plans pile up unfinished, and building outpaces real use | Check: warns above 3 plans in progress |
| Changing hard-to-reverse choices repeatedly | Rework, and old values keep coming back | Plans state when to reconsider; check: list of retired values |
| Long stacks of branches merged in one go | PRs too large to review or roll back | Rule: at most 2 stacked branches; `ws sync` lists worktrees to clean up |
| Merging although CI has failed | Broken code on the trunk | Tool: no merge when CI fails or is missing, and the checked commit is pinned |
| Piping checks into `tail` | Failures look like successes | Check: blocked in Claude Code |
| Rerunning flaky failures and moving on | Real problems stay hidden | Log; the second occurrence must be dealt with |
| Relying on each agent's private memory | Lost when switching machine or tool | Rule: only files in the repository count as status |
| Approving routine PRs one by one | You become the bottleneck, and approval turns into a reflex | Tool: `ws ship` merges in every repository once CI is green; plans are confirmed before development instead |
| Having an agent log in as you to approve | Approval means nothing, and nobody can tell who approved | Rule: not allowed; merging needs no approval, and a repository that does need it uses GitHub branch protection |
| Sending passwords in a conversation | They stay in the session records | Rule: give only the credential file name; rotate any already sent |
| Just saying "continue" | The agent decides what to do and when it is finished | Name the plan items and the stopping condition; see the prompts in `workflow.md` |
| Several unrelated topics in one message | Contexts interfere and items get missed | One topic per session; write other ideas down as new draft plans |
| Adding more and more process | The process itself needs debugging | The template has one main path; `/retro` asks first what can be deleted |

## Deliberately left out

- Deployment and release process: it differs from project to project, so define it there.
- Automatic review bots: a model that is not strong enough gives many false alarms and blocks merging. Start with the independent review subagent.
- Large numbers of parallel subagents: expensive, and designs drift. Use them only for independent mechanical work.
