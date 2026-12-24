#!/usr/bin/env python3
"""Claude Code PreToolUse hook: stop shell commands that have caused lost work.

This is a guardrail against habits, not a security boundary: `bash -c "..."` and aliases get past it.
Exit code 2 blocks the call and shows stderr to the agent.
"""
import json
import re
import sys

GIT = r"\bgit(?:\s+-C\s+\S+|\s+-c\s+\S+|\s+--[\w-]+(?:=\S+)?)*\s+"
ARGS = r"(?:[^\n;&|]*\s)?"
RULES = [
    (GIT + r"stash\b(?!\s+(?:list|show)\b)", "git stash is not allowed: all worktrees share one stash, so it can sweep up another session's changes. Use ./ws task new to get a separate worktree."),
    (GIT + r"push\s+" + ARGS + r"(?:--force\S*|-[a-zA-Z]*f[a-zA-Z]*|\+\S+)(?=\s|$|[;&|])", "Force-pushing is not allowed. Fix it with a new commit, or resubmit under another branch name."),
    (GIT + r"reset\s+" + ARGS + r"--hard\b", "git reset --hard is not allowed: it discards uncommitted changes. Check git status and let the user decide."),
    (GIT + r"(?:commit|push|merge)\s+" + ARGS + r"--no-verify\b", "Do not skip the commit checks. Fix what they report."),
    (r"(?:\bci/check\.sh|\bws\s+(?:check|ship|merge))\b[^\n;&|]*(?:\d?>&\d\s*)?\|(?!\|)", "Do not pipe a check command: the pipe hides its exit code. Write the output to a file first if you need part of it."),
]


def strip_text(command):
    """Drop heredoc bodies and quoted strings, so commit messages that mention a command are not blocked."""
    command = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", r"\3", command, flags=re.S | re.M)
    return re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "_", command, flags=re.S)


def blocked(command):
    text = strip_text(command)
    return next((reason for rx, reason in RULES if re.search(rx, text)), None)


def main():
    try:
        command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    except (ValueError, AttributeError):
        return 0
    reason = blocked(command) if isinstance(command, str) else None
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
