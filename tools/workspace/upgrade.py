#!/usr/bin/env python3
"""Copy template-owned files into a workspace: upgrade.py <template> <workspace>.

Project-owned files (plans, handoffs, decisions, project code) are never touched.
In AGENTS.md only the block between the template markers is replaced.
"""
import os
import re
import shutil
import sys
from pathlib import Path

BLOCK = re.compile(r"<!-- template:begin.*?<!-- template:end -->", re.S)


def copy(src, dst):
    """Write next to the target, then rename: the running `ws` may be the file being replaced."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".new")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def upgrade(template, target):
    new = BLOCK.search((template / "AGENTS.md").read_text(encoding="utf-8"))
    agents = target / "AGENTS.md"
    text = agents.read_text(encoding="utf-8")
    if not new or len(BLOCK.findall(text)) != 1:
        raise SystemExit("The template markers in AGENTS.md are incomplete; nothing was changed")
    for line in (template / "tools/workspace/managed.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        src = template / line
        for f in ([src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file() and "__pycache__" not in p.parts)):
            copy(f, target / f.relative_to(template))
    agents.write_text(BLOCK.sub(lambda _: new.group(0), text), encoding="utf-8")


if __name__ == "__main__":
    upgrade(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
