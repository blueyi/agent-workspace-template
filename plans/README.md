# Plans

Create one with `./ws plan new <topic> [title]` and see their statuses with `./ws plan list`. `ci/check.sh` enforces this format:

- File name: `<topic>-plan.md`.
- Status line at the top, `**Status: ...**`, with one of: `Draft (awaiting confirmation)`, `Confirmed (not started)`, `Confirmed (in progress)`, `Confirmed (paused)`, `Done`, `Merged into <file>`.
- A confirmed plan needs a `## Checklist`. Each item's status is one of: `Todo`, `In progress`, `Done`, `Paused`, `Blocked (reason)`.
- A plan can be `Done` only when every item is, and the status line must be updated once they all are.
