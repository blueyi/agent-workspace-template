#!/usr/bin/env bash
# Everything that defines "passes" for {{NAME}}: format, lint, types, tests, build.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "{{NAME}}: ci/check.sh is not configured yet" >&2
exit 1
