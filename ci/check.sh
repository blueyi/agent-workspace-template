#!/usr/bin/env bash
# Checks for the workspace itself. Each project has its own ci/check.sh: ./ws check <project>
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
rc=0
step() { echo "==> $*"; "$@" || { echo "FAILED: $*" >&2; rc=1; }; }

step python3 tools/workspace/lint.py
step bash -n ws
step python3 -m unittest discover -q -s tools/workspace -p 'test_*.py'
[ $rc -eq 0 ] && echo "All checks passed"
exit $rc
