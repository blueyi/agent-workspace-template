#!/usr/bin/env bash
# The single definition of "passes": agents, git hooks and CI all run this script.
#   ci/check.sh              workspace checks plus every projects/*/ci/check.sh
#   ci/check.sh <project>..  workspace checks plus the named projects
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
rc=0
step() { echo "==> $*"; "$@" || { echo "失败：$*" >&2; rc=1; }; }

step python3 tools/workspace/lint.py
step bash -n ws
step python3 -m unittest discover -q -s tools/workspace -p 'test_*.py'

if [ $# -eq 0 ]; then
  for d in projects/*/; do [ -d "$d" ] && set -- "$@" "$d"; done
fi
for p in "$@"; do
  p="${p%/}"; p="projects/${p#projects/}"
  if [ -x "$p/ci/check.sh" ]; then step "$p/ci/check.sh"
  else echo "失败：$p 没有可执行的 ci/check.sh" >&2; rc=1; fi
done
[ $rc -eq 0 ] && echo "全部检查通过"
exit $rc
