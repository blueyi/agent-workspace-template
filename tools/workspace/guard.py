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
    (GIT + r"stash\b(?!\s+(?:list|show)\b)", "禁用 git stash：stash 栈由所有 worktree 共用，会卷走其他会话的改动。用 ./ws task new 建独立 worktree。"),
    (GIT + r"push\s+" + ARGS + r"(?:--force\S*|-[a-zA-Z]*f[a-zA-Z]*|\+\S+)(?=\s|$|[;&|])", "禁止强推。用新提交修正，或换分支名重提。"),
    (GIT + r"reset\s+" + ARGS + r"--hard\b", "禁止 git reset --hard：会丢掉未提交的改动。先看 git status，再由用户决定。"),
    (GIT + r"(?:commit|push|merge)\s+" + ARGS + r"--no-verify\b", "禁止跳过提交检查，修复检查报的问题。"),
    (r"(?:\bci/check\.sh|\bws\s+(?:check|ship|merge))\b[^\n;&|]*(?:\d?>&\d\s*)?\|(?!\|)", "检查命令后不要接管道：管道会吞掉失败的退出码。需要截取输出时先写入文件。"),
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
