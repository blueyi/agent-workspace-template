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
PLAN_STATUS = re.compile(r"^\*\*状态：(草案（待确认）|已确认（(?:待开发|开发中|暂停)）|已完成|已并入 .+)\*\*", re.M)
ITEM_STATUS = re.compile(r"^(待开发|开发中|已完成|暂停|阻塞（.+）)$")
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
        err("CLAUDE.md 必须是指向 AGENTS.md 的软链接")
    text = (root / "AGENTS.md").read_text(encoding="utf-8")
    if len(text.splitlines()) > MAX_AGENTS:
        err(f"AGENTS.md 超过 {MAX_AGENTS} 行：流程细节移到 docs/，只留每次都要遵守的规则")
    if text.count("<!-- template:begin") != 1 or text.count("<!-- template:end -->") != 1:
        err("AGENTS.md 缺少 template:begin / template:end 标记，ws upgrade 无法更新")


def check_handoff(root, err, warn):
    for f in [root / ".agent/HANDOFF.md", *sorted((root / ".agent/handoff").glob("*.md"))]:
        rel, text = f.relative_to(root), f.read_text(encoding="utf-8")
        if len(text.splitlines()) > MAX_HANDOFF:
            err(f"{rel} 超过 {MAX_HANDOFF} 行：历史移到 .agent/archive/")
        if f.name == "HANDOFF.md":
            continue
        card = section(text, "进度卡片")
        if card is None:
            err(f"{rel} 缺少“## 进度卡片”")
        elif len([x for x in card.splitlines() if x.strip()]) > MAX_CARD:
            err(f"{rel} 的进度卡片超过 {MAX_CARD} 行：只写现状")


def plan_items(text):
    """Return the status cells of the checklist table, or None without the section."""
    body = section(text, "待开发清单")
    if body is None:
        return None
    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in body.splitlines() if x.strip().startswith("|")]
    if not rows or "状态" not in rows[0]:
        return []
    col = rows[0].index("状态")
    return [r[col] if len(r) > col else "" for r in rows[2:]]


def check_plans(root, err, warn):
    active = 0
    for f in sorted((root / "plans").glob("*.md")):
        rel, text = f.relative_to(root), f.read_text(encoding="utf-8")
        if f.name == "README.md":
            continue
        if not f.name.endswith("-plan.md"):
            err(f"{rel} 应命名为 <主题>-plan.md")
        m = PLAN_STATUS.search("\n".join(text.splitlines()[:8]))
        if not m:
            err(f"{rel} 开头缺少合法的状态行（见 plans/README.md）")
            continue
        status, items = m.group(1), plan_items(text)
        active += status == "已确认（开发中）"
        if status.startswith("草案") or status.startswith("已并入"):
            continue
        if not items:
            err(f"{rel} 状态是“{status}”，但没有待开发清单")
            continue
        for s in items:
            if not ITEM_STATUS.match(s):
                err(f"{rel} 待开发清单里有不合法的状态：{s or '（空）'}")
        if status == "已完成" and any(s != "已完成" for s in items):
            err(f"{rel} 标为已完成，但清单里还有未完成的项")
        if status != "已完成" and all(s == "已完成" for s in items):
            err(f"{rel} 清单已全部完成，请更新开头的状态行")
    if active > MAX_ACTIVE_PLANS:
        warn(f"同时开发中的方案有 {active} 个（建议不超过 {MAX_ACTIVE_PLANS} 个）：先收尾再开新方向")


def check_decisions(root, err, warn):
    ids = re.findall(r"^## ADR-(\d+)", (root / ".agent/DECISIONS.md").read_text(encoding="utf-8"), re.M)
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        err(f"ADR-{i} 编号重复：后写的一方改号")
    if len(ids) > MAX_ADRS:
        warn(f"生效的 ADR 有 {len(ids)} 条（建议不超过 {MAX_ADRS} 条）：被取代的移到 .agent/archive/")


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
            err(f"{rel} 看起来是凭据文件，不能进 Git")
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for no, line in enumerate(text.splitlines(), 1):
            for label, rx in SECRETS:
                if rx.search(line):
                    err(f"{rel}:{no} 疑似凭据（{label}）")  # never print the match itself
            if rel.startswith(".agent/"):
                continue  # decisions and landmines may name retired values
            for literal, reason in banned:
                if literal in line:
                    err(f"{rel}:{no} 出现已废弃的值 {literal}：{reason}")


def check_shell(root, err, warn):
    """macOS bash 3.2 reads the bytes of a following CJK character as part of an unbraced variable name."""
    for rel in tracked(root):
        head = (root / rel).read_bytes()[:64].split(b"\n")[0]
        if not (head.startswith(b"#!") and b"sh" in head):
            continue
        for no, line in enumerate((root / rel).read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7f]", line):
                err(f"{rel}:{no} 变量后紧跟中文字符，在 macOS 的 bash 3.2 上会出错：写成 ${{变量名}}")


def check_projects(root, err, warn):
    """Project code lives in its own repository, never in the workspace history."""
    listed = [x.split()[0] for x in (root / "repos.list").read_text(encoding="utf-8").splitlines()
              if len(x.split()) >= 2 and not x.lstrip().startswith("#")]
    for n in sorted({n for n in listed if listed.count(n) > 1}):
        err(f"repos.list 里 {n} 重复登记")
    out = subprocess.run(["git", "-C", str(root), "ls-files", "projects"], check=True, capture_output=True, text=True).stdout
    for f in out.splitlines():
        if f != "projects/README.md":
            err(f"{f} 被提交进了工作区：项目代码应在它自己的仓库里（./ws new 或 ./ws add）")


def run(root):
    errors, warnings = [], []
    for check in (check_agents, check_handoff, check_plans, check_decisions, check_content, check_shell, check_projects):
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
        print(f"提醒：{w}")
    for e in errors:
        print(f"错误：{e}", file=sys.stderr)
    print("内容与格式检查未通过" if errors else "内容与格式检查通过")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
