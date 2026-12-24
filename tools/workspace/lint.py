#!/usr/bin/env python3
"""Workspace checks. Standard library only; must run on macOS and Linux."""
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_AGENTS, MAX_HANDOFF, MAX_CARD = 150, 80, 8
MAX_ACTIVE_PLANS, MAX_ADRS = 3, 40
PLAN_STATUS = re.compile(r"^\*\*Status: (Draft \(awaiting confirmation\)|Confirmed \((?:not started|in progress|paused)\)|Done|Merged into .+)\*\*", re.M)
ITEM_STATUS = re.compile(r"^(Todo|In progress|Done|Paused|Blocked \(.+\))$")
SECRETS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("API key", re.compile(r"\bsk-[A-Za-z0-9_-]{32,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{20,}")),
]
SECRET_FILES = [".env", ".env.*", "*.pem", "*.key", "*.p12", "id_rsa", "id_ed25519"]
SECRET_FILES_OK = [".env.example", ".env.sample", ".env.template"]


def matches(path, patterns):
    """fnmatch, plus a trailing slash meaning 'everything below'."""
    return any(fnmatch.fnmatchcase(path, p + "*" if p.endswith("/") else p) for p in patterns)


def section(text, title):
    m = re.search(rf"^## {re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def tracked(root):
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "-co", "--exclude-standard"],
                         check=True, capture_output=True).stdout.decode()
    return [f for f in out.split("\0") if f and (root / f).is_file() and not (root / f).is_symlink()]


def check_agents(root, err, warn):
    link = root / "CLAUDE.md"
    if not (link.is_symlink() and str(link.readlink()) == "AGENTS.md"):
        err("CLAUDE.md must be a symlink to AGENTS.md")
    text = (root / "AGENTS.md").read_text(encoding="utf-8")
    if len(text.splitlines()) > MAX_AGENTS:
        err(f"AGENTS.md exceeds {MAX_AGENTS} lines: move details to docs/ and keep only rules that always apply")
    if text.count("<!-- template:begin") != 1 or text.count("<!-- template:end -->") != 1:
        err("AGENTS.md lacks the template:begin / template:end markers that ws upgrade needs")


def check_handoff(root, err, warn):
    for f in [root / ".agent/HANDOFF.md", *sorted((root / ".agent/handoff").glob("*.md"))]:
        rel, text = f.relative_to(root), f.read_text(encoding="utf-8")
        if len(text.splitlines()) > MAX_HANDOFF:
            err(f"{rel} exceeds {MAX_HANDOFF} lines: move history to .agent/archive/")
        if f.name == "HANDOFF.md":
            continue
        card = section(text, "Progress card")
        if card is None:
            err(f"{rel} lacks a '## Progress card' section")
        elif len([x for x in card.splitlines() if x.strip()]) > MAX_CARD:
            err(f"{rel}: the progress card exceeds {MAX_CARD} lines; describe only the current state")


def plan_items(text):
    """Return the status cells of the checklist table, or None without the section."""
    body = section(text, "Checklist")
    if body is None:
        return None
    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in body.splitlines() if x.strip().startswith("|")]
    if not rows or "Status" not in rows[0]:
        return []
    col = rows[0].index("Status")
    return [r[col] if len(r) > col else "" for r in rows[2:]]


def check_plans(root, err, warn):
    active = 0
    for f in sorted((root / "plans").glob("*.md")):
        rel, text = f.relative_to(root), f.read_text(encoding="utf-8")
        if f.name == "README.md":
            continue
        if not f.name.endswith("-plan.md"):
            err(f"{rel} should be named <topic>-plan.md")
        m = PLAN_STATUS.search("\n".join(text.splitlines()[:8]))
        if not m:
            err(f"{rel} lacks a valid status line at the top (see plans/README.md)")
            continue
        status, items = m.group(1), plan_items(text)
        active += status == "Confirmed (in progress)"
        if status.startswith("Draft") or status.startswith("Merged into"):
            continue
        if not items:
            err(f"{rel} has status '{status}' but no checklist")
            continue
        for s in items:
            if not ITEM_STATUS.match(s):
                err(f"{rel} has an invalid checklist status: {s or '(empty)'}")
        if status == "Done" and any(s != "Done" for s in items):
            err(f"{rel} is marked Done but has unfinished checklist items")
        if status != "Done" and all(s == "Done" for s in items):
            err(f"{rel}: every checklist item is done; update the status line")
    if active > MAX_ACTIVE_PLANS:
        warn(f"{active} plans are in progress (at most {MAX_ACTIVE_PLANS} recommended): finish some before starting more")


def check_decisions(root, err, warn):
    ids = re.findall(r"^## ADR-(\d+)", (root / ".agent/DECISIONS.md").read_text(encoding="utf-8"), re.M)
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        err(f"ADR-{i} is used twice: renumber the later one")
    if len(ids) > MAX_ADRS:
        warn(f"{len(ids)} active ADRs (at most {MAX_ADRS} recommended): move superseded ones to .agent/archive/")


def banned_rules(root):
    f = root / ".agent/banned-literals.txt"
    for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        if line.strip() and not line.startswith("#"):
            literal, _, reason = line.partition("=>")
            yield literal.strip(), reason.strip()


def check_content(root, err, warn):
    banned = list(banned_rules(root)) if (root / "repos.list").exists() else list(banned_rules(ROOT))
    for rel in tracked(root):
        name = Path(rel).name
        if matches(name, SECRET_FILES) and not matches(name, SECRET_FILES_OK):
            err(f"{rel} looks like a credentials file and must not be in Git")
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for no, line in enumerate(text.splitlines(), 1):
            for label, rx in SECRETS:
                if rx.search(line):
                    err(f"{rel}:{no} possible credential ({label})")  # never print the match itself
            if rel.startswith(".agent/"):
                continue  # decisions and landmines may name retired values
            for literal, reason in banned:
                if literal in line:
                    err(f"{rel}:{no} retired value {literal}: {reason}")


def check_projects(root, err, warn):
    """Project code lives in its own repository, never in the workspace history."""
    listed = [x.split()[0] for x in (root / "repos.list").read_text(encoding="utf-8").splitlines()
              if len(x.split()) >= 2 and not x.lstrip().startswith("#")]
    for n in sorted({n for n in listed if listed.count(n) > 1}):
        err(f"{n} is listed twice in repos.list")
    out = subprocess.run(["git", "-C", str(root), "ls-files", "projects"], check=True, capture_output=True, text=True).stdout
    for f in out.splitlines():
        if f != "projects/README.md":
            err(f"{f} is committed to the workspace: project code belongs in its own repository (./ws new or ./ws add)")


def run(root):
    errors, warnings = [], []
    for check in (check_agents, check_handoff, check_plans, check_decisions, check_content, check_projects):
        check(root, errors.append, warnings.append)
    return errors, warnings


def is_t0(rules_file, files_file):
    rules = [x.strip() for x in Path(rules_file).read_text(encoding="utf-8").splitlines()]
    rules = [x for x in rules if x and not x.startswith("#")]
    files = [x for x in Path(files_file).read_text(encoding="utf-8").splitlines() if x]
    return bool(files) and all(matches(f, rules) for f in files)


def main(argv):
    if argv[:1] == ["--t0"]:
        return 0 if is_t0(argv[1], argv[2]) else 1
    if argv[:1] == ["--content"]:  # a project repository: only the checks that apply to any code
        errors, warnings = [], []
        check_content(Path(argv[1]).resolve(), errors.append, warnings.append)
    else:
        errors, warnings = run(ROOT)
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    print("Content and format checks failed" if errors else "Content and format checks passed")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
