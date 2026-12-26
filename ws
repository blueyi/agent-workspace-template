#!/usr/bin/env bash
# Workspace tool: project repositories, sync, handoff, worktrees, plans, ADRs and gated merges.
# Works with the bash 3.2 shipped by macOS: no associative arrays, mapfile or GNU-only flags.
# <project> is a directory under projects/, or `workspace` for this repository itself.
#
#   ./ws init <workspace> [session]     run once after creating a workspace from the template; session defaults to the host name
#   ./ws new <project> [owner/repo]     create projects/<project>/ and a private GitHub repository, and register it in repos.list
#   ./ws add <url> [project]            clone an existing repository into projects/ and register it
#   ./ws sync                           update the workspace and every project; print progress cards and worktrees to clean up
#   ./ws brief                          print progress cards and open plans only (offline)
#   ./ws status                         branches and changes of the workspace, projects and worktrees
#   ./ws task new <project> <task>      create .worktrees/<project>/<task> from the latest trunk, or resume its branch
#   ./ws task done <project> <task> [--keep-branch]   remove it if clean and merged; --keep-branch removes only the directory
#   ./ws check [project [task]]         run ci/check.sh for the workspace, a project or one of its tasks
#   ./ws ship <project> <task> <title> <body-file> [--no-merge]    check, push, open a PR, wait for CI, then merge
#   ./ws merge <project> <pr>           merge an open PR under the same conditions: CI green, latest trunk included
#   ./ws plan new <topic> [title]       create plans/<topic>-plan.md
#   ./ws plan list                      list every plan with its status
#   ./ws adr <title>                    append a decision with the next number
#   ./ws handoff [message]              check and push .agent/, plans/ and repos.list
#   ./ws upgrade                        update tools and shared rules from the template; changes files, never commits
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
TOOLS="$ROOT/tools/workspace"
HANDOFF_PATHS=".agent plans repos.list"

die() { echo "ws: $*" >&2; exit 1; }
usage() { sed -n '4,21p' "$ROOT/ws" | sed 's/^# \{0,1\}//'; }
valid_name() { printf '%s' "$1" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]*$' || die "names may only contain letters, digits, dots, underscores and hyphens: $1"; }
repos() { [ -f "$ROOT/repos.list" ] || return 0; awk '!/^[[:space:]]*#/ && NF >= 2 {print $1, $2}' "$ROOT/repos.list"; }
registered() { repos | awk -v n="$1" '$1 == n {found = 1} END {exit !found}'; }
register() { registered "$1" || printf '%s %s\n' "$1" "$2" >> "$ROOT/repos.list"; }
project_name() { valid_name "$1"; [ "$1" != workspace ] || die "'workspace' means the workspace itself and cannot be a project name"; }
# Main checkout of a project; sets DIR instead of printing so that `die` ends the script.
find_project() {
  valid_name "$1"
  if [ "$1" = workspace ]; then DIR="$ROOT"; return; fi
  DIR="$ROOT/projects/$1"
  [ -e "$DIR/.git" ] || die "no project ${1}: create it with ./ws new, or clone a registered one with ./ws sync"
}
find_task() {
  valid_name "$1"; valid_name "$2"; DIR="$ROOT/.worktrees/$1/$2"
  [ -e "$DIR/.git" ] || die "no task $1/$2: run ./ws task new $1 $2 first"
}
trunk_of() {
  local t
  t="$(git -C "$1" symbolic-ref -q --short refs/remotes/origin/HEAD)"
  printf '%s\n' "${t:-origin/main}" | sed 's#^origin/##'
}
# Share the workspace commit hooks, unless the project manages its own.
link_hooks() {
  local cur
  cur="$(git -C "$1" config --local core.hooksPath || true)"
  case "$cur" in ""|*/.githooks) ;; *) return 0 ;; esac
  [ ! -e "$1/.pre-commit-config.yaml" ] && [ ! -e "$1/.husky" ] || return 0
  git -C "$1" config core.hooksPath "$ROOT/.githooks"
}
branch_of() { git -C "$1" symbolic-ref -q --short HEAD || echo "(detached)"; }
dirty_tracked() { [ -n "$(git -C "$1" status --porcelain -uno)" ]; }
session_name() {
  local n=""
  [ -f "$ROOT/.ws.local" ] && n="$(sed -n 's/^name=//p' "$ROOT/.ws.local" | head -1)"
  [ -n "$n" ] || n="$(hostname | cut -d. -f1)"
  printf '%s\n' "$n"
}

# Replace {{KEY}} literally. Python keeps this safe for any title and identical on macOS and Linux.
render() {
  python3 - "$@" <<'PY'
import os, sys
src, dst, *pairs = sys.argv[1:]
os.makedirs(os.path.dirname(dst), exist_ok=True)
text = open(src, encoding="utf-8").read()
for pair in pairs:
    key, value = pair.split("=", 1)
    text = text.replace("{{" + key + "}}", value)
open(dst, "w", encoding="utf-8").write(text)
PY
}

setup_local() {
  git -C "$ROOT" config core.hooksPath .githooks
  local n card
  n="$(session_name)"; card="$ROOT/.agent/handoff/$n.md"
  if [ ! -e "$card" ]; then
    render "$TOOLS/templates/handoff.md" "$card" "NAME=$n" "DATE=$(date +%Y-%m-%d)" || return 1
    echo "created .agent/handoff/$n.md"
  fi
}

cmd_init() {
  [ $# -ge 1 ] || die "usage: ./ws init <workspace> [session]"
  valid_name "$1"
  [ -f "$ROOT/.agent/TEMPLATE_SOURCE" ] || die ".agent/TEMPLATE_SOURCE is missing; this workspace was not created from the template"
  grep -q '{{PROJECT}}' "$ROOT/AGENTS.md" || die "already initialised"
  if [ $# -ge 2 ]; then valid_name "$2"; echo "name=$2" > "$ROOT/.ws.local"; fi
  render "$ROOT/AGENTS.md" "$ROOT/AGENTS.md" "PROJECT=$1" || die "could not write AGENTS.md"
  render "$TOOLS/templates/README.md" "$ROOT/README.md" "PROJECT=$1" || die "could not write README.md"
  setup_local || die "could not create the handoff note"
  echo "Initialised ${1}. Next: fill in 'This workspace' in AGENTS.md, run ./ws check, then commit and push."
}

update_repo() { # <dir> <label>
  local dir="$1" label="$2" br trunk
  git -C "$dir" remote get-url origin >/dev/null 2>&1 || { echo "${label}: no origin, the code exists only on this machine"; return 1; }
  GIT_TERMINAL_PROMPT=0 git -C "$dir" fetch -q --prune origin || { echo "${label}: fetch failed, the local copy may be out of date"; return 1; }
  br="$(branch_of "$dir")"; trunk="$(trunk_of "$dir")"
  if [ "$br" != "$trunk" ]; then echo "${label}: on branch ${br}, fetched only"; return 0; fi
  if dirty_tracked "$dir"; then echo "${label}: uncommitted changes on ${trunk}, fetched only"; return 1; fi
  git -C "$dir" rev-parse -q --verify "origin/$trunk" >/dev/null || { echo "${label}: the remote has no ${trunk} yet, skipped"; return 0; }
  git -C "$dir" merge -q --ff-only "origin/$trunk" 2>/dev/null || { echo "${label}: $trunk has diverged from origin/${trunk}, resolve it by hand"; return 1; }
  if [ "$(git -C "$dir" rev-list --count "origin/$trunk..HEAD")" != 0 ]; then echo "${label}: $trunk has unpushed commits"; return 1; fi
  echo "${label}: $trunk $(git -C "$dir" log -1 --format='%h %s')"
}

cmd_sync() {
  local rc=0 name url d
  setup_local || rc=1
  update_repo "$ROOT" workspace || rc=1
  while read -r name url; do
    [ -n "$name" ] || continue
    project_name "$name"
    if [ -e "$ROOT/projects/$name/.git" ]; then
      update_repo "$ROOT/projects/$name" "$name" </dev/null || rc=1
    elif GIT_TERMINAL_PROMPT=0 git clone -q "$url" "$ROOT/projects/$name" </dev/null; then echo "${name}: cloned"
    else echo "${name}: clone failed"; rc=1; continue; fi
    link_hooks "$ROOT/projects/$name"
  done <<EOF
$(repos)
EOF
  for d in "$ROOT"/projects/*/; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    registered "$name" || { echo "projects/$name is not registered, so other machines cannot get it: run ./ws new $name, or ./ws add"; rc=1; }
  done
  cmd_brief
  stale_tasks
  [ $rc -eq 0 ] || echo "Sync is incomplete. Resolve the messages above before starting work." >&2
  return $rc
}

cmd_brief() {
  local f
  echo; echo "== Progress cards (.agent/handoff/) =="
  for f in "$ROOT"/.agent/handoff/*.md; do
    [ -e "$f" ] || continue
    if [ "$(basename "$f" .md)" = "$(session_name)" ]; then echo "[$(basename "$f" .md)] (this session)"; else echo "[$(basename "$f" .md)]"; fi
    awk '/^## /{p=($0 ~ /^## Progress card/); next} p && NF' "$f"
  done
  echo; echo "== Open plans =="
  cmd_plan list | grep -Ev '^(Done|Merged into)' || true
}

cmd_status() {
  local name url
  show_repo "$ROOT" workspace
  while read -r name url; do
    [ -n "$name" ] || continue
    if [ -e "$ROOT/projects/$name/.git" ]; then show_repo "$ROOT/projects/$name" "$name"; else echo "${name}: not cloned (./ws sync)"; fi
  done <<EOF
$(repos)
EOF
  for_each_task show_task
}
show_repo() { echo "${2}: $(git -C "$1" status -sb | head -1), $(git -C "$1" status --porcelain | wc -l | tr -d ' ') changed file(s)"; }

for_each_task() {
  local d
  for d in "$ROOT"/.worktrees/*/*; do [ -e "$d/.git" ] && "$1" "$d"; done
  return 0
}
task_label() { printf '%s\n' "${1#"$ROOT/.worktrees/"}"; }
show_task() { show_repo "$1" "task $(task_label "$1")"; }

# Squash merges leave no ancestry, so also accept a merged PR whose head is exactly the local tip.
is_merged() {
  local dir="$1" br tip
  br="$(branch_of "$dir")"; tip="$(git -C "$dir" rev-parse HEAD)"
  # A fresh branch with no commits of its own is not "merged".
  if [ "$tip" = "$(git -C "$dir" config "branch.$br.wsBase" 2>/dev/null)" ]; then return 1; fi
  git -C "$dir" merge-base --is-ancestor HEAD "origin/$(trunk_of "$dir")" 2>/dev/null && return 0
  command -v gh >/dev/null 2>&1 || return 1
  (cd "$dir" && gh pr list --head "$br" --state merged --json headRefOid --jq '.[].headRefOid' 2>/dev/null) | grep -Fxq "$tip"
}
stale_one() { if is_merged "$1"; then echo "can be cleaned up: ./ws task done $(task_label "$1" | tr / ' ') (merged)"; fi; }
stale_tasks() { for_each_task stale_one; }

cmd_task() {
  local action="${1:-}" project="${2:-}" task="${3:-}" repo dir trunk common br tip
  [ $# -ge 3 ] || die "usage: ./ws task new <project> <task> | done <project> <task> [--keep-branch]"
  valid_name "$task"
  case "$action" in
    new)
      find_project "$project"; repo="$DIR"; dir="$ROOT/.worktrees/$project/$task"
      [ ! -e "$dir" ] || die "$dir already exists"
      git -C "$repo" fetch -q --prune origin || die "fetch failed; not branching from a possibly stale base"
      trunk="$(trunk_of "$repo")"
      git -C "$repo" worktree prune
      br="task/$task"
      # Resume a branch kept here or pushed by another session instead of starting a second one.
      if git -C "$repo" rev-parse -q --verify "refs/heads/$br" >/dev/null; then
        git -C "$repo" worktree add -q "$dir" "$br" || die "could not create the worktree"
      elif git -C "$repo" rev-parse -q --verify "refs/remotes/origin/$br" >/dev/null; then
        git -C "$repo" worktree add -q --track -b "$br" "$dir" "origin/$br" || die "could not create the worktree"
      fi
      if [ -e "$dir/.git" ]; then
        echo "Resumed existing branch $br in .worktrees/$project/$task ($(git -C "$dir" log -1 --format='%h %s'))"
        git -C "$dir" rev-parse -q --verify "origin/$br" >/dev/null && ! git -C "$dir" merge-base --is-ancestor "origin/$br" HEAD &&
          echo "warning: origin/$br has commits that are not here; merge them first" >&2
        return 0
      fi
      git -C "$repo" worktree add -q --no-track -b "task/$task" "$dir" "origin/$trunk" || die "could not create the worktree"
      git -C "$dir" config "branch.task/$task.wsBase" "$(git -C "$dir" rev-parse HEAD)"
      echo "Created .worktrees/$project/$task (branch task/${task}, based on $trunk $(git -C "$dir" log -1 --format=%h))" ;;
    done)
      find_task "$project" "$task"; dir="$DIR"
      [ -z "$(git -C "$dir" status --porcelain)" ] || die "$task has uncommitted changes, not removing it"
      common="$(cd "$dir" && cd "$(git rev-parse --git-common-dir)" && pwd)"
      br="$(branch_of "$dir")"
      git -C "$dir" fetch -q --prune origin 2>/dev/null || true
      tip="$(git -C "$dir" rev-parse HEAD)"
      if [ "${4:-}" != --keep-branch ] && ! is_merged "$dir"; then
        die "$br is not merged, not removing it; use --keep-branch to remove only the directory"
      fi
      git --git-dir="$common" worktree remove "$dir" || die "could not remove the worktree"
      if [ "${4:-}" = --keep-branch ]; then echo "Removed the directory, kept branch $br"
      else
        # Repositories attached with `ws add` may not delete merged branches themselves.
        if [ "$(git --git-dir="$common" rev-parse -q --verify "refs/remotes/origin/$br")" = "$tip" ]; then
          git --git-dir="$common" push -q origin --delete "$br" || echo "warning: could not delete $br on the remote" >&2
        fi
        git --git-dir="$common" branch -q -D "$br" && echo "Cleaned up $project/$task"; fi ;;
    *) die "unknown action: task $action" ;;
  esac
}

cmd_new() {
  [ $# -ge 1 ] && [ $# -le 2 ] || die "usage: ./ws new <project> [owner/repo]"
  project_name "$1"
  local name="$1" slug="${2:-}" dir="$ROOT/projects/$1" owner
  if registered "$name"; then die "$name is already in repos.list; clone it with ./ws sync"; fi
  if [ -z "$slug" ]; then
    owner="$(git -C "$ROOT" remote get-url origin 2>/dev/null | sed -n 's#^.*github\.com[:/]\([^/]*\)/.*#\1#p')"
    [ -n "$owner" ] || owner="$(gh api user --jq .login)" || die "gh is not logged in; run gh auth login first"
    slug="$owner/$name"
  fi
  printf '%s' "$slug" | grep -Eq '^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$' || die "the repository must be written as owner/repo: $slug"
  if git -C "$dir" remote get-url origin >/dev/null 2>&1; then die "projects/$name already has an origin; register it with ./ws add <url> $name"; fi
  if gh repo view "$slug" >/dev/null 2>&1; then die "${slug} already exists on GitHub: attach it with ./ws add, or choose another name"; fi
  if [ ! -e "$dir" ]; then scaffold "$name" "$dir" || die "could not create the skeleton"
  elif [ ! -e "$dir/.git" ]; then die "projects/$name exists but is not a Git repository: run git init and commit there, then retry"; fi
  link_hooks "$dir"
  if ! git -C "$dir" rev-parse -q --verify HEAD >/dev/null; then
    git -C "$dir" add -A && git -C "$dir" commit -q -m "Start $name" || die "the first commit failed; fix it and run the same command again"
  fi
  [ -z "$(git -C "$dir" status --porcelain)" ] || die "projects/$name has uncommitted changes; commit them first"
  gh repo create "$slug" --private --source "$dir" --remote origin --push || die "creating or pushing the GitHub repository failed; the code is still in projects/$name"
  gh repo edit "$slug" --enable-squash-merge --delete-branch-on-merge >/dev/null || echo "warning: could not enable automatic branch deletion after merge; enable it in the repository settings" >&2
  register "$name" "$(git -C "$dir" remote get-url origin)"
  echo "Created projects/$name with private repository ${slug}."
  echo "Next: push the registration with ./ws handoff, then fill in AGENTS.md and ci/check.sh in a first task. CI fails until that is done."
}

scaffold() { # <name> <dir>
  local t="$TOOLS/templates/project" f
  (cd "$t" && find . -type f) | while read -r f; do
    f="${f#./}"
    render "$t/$f" "$2/$(printf '%s' "$f" | sed 's#^dot-#.#; s#/dot-#/.#g')" "NAME=$1" || exit 1
  done || return 1
  chmod +x "$2/ci/check.sh" && ln -s AGENTS.md "$2/CLAUDE.md" && git -C "$2" init -q && git -C "$2" symbolic-ref HEAD refs/heads/main
}

cmd_add() {
  [ $# -ge 1 ] && [ $# -le 2 ] || die "usage: ./ws add <url> [project]"
  local url="$1" name dir cur
  name="${2:-$(basename "$url" .git)}"; project_name "$name"; dir="$ROOT/projects/$name"
  if registered "$name"; then die "$name is already in repos.list"; fi
  if [ -e "$dir/.git" ]; then
    cur="$(git -C "$dir" remote get-url origin 2>/dev/null)"
    [ "$cur" = "$url" ] || die "the origin of projects/$name is ${cur:-(none)}, not $url"
  else
    [ ! -e "$dir" ] || die "projects/$name exists but is not a Git repository"
    git clone -q "$url" "$dir" || die "clone failed"
  fi
  link_hooks "$dir"; register "$name" "$url"
  [ -x "$dir/ci/check.sh" ] || echo "warning: $name has no ci/check.sh; ./ws ship needs one"
  echo "Added projects/${name}. Push the registration with ./ws handoff"
}

cmd_check() {
  [ $# -gt 0 ] || { "$ROOT/ci/check.sh"; return; }
  if [ $# -ge 2 ]; then find_task "$1" "$2"; else find_project "$1"; fi
  check_repo "$DIR"
}
check_repo() {
  if [ "$1" != "$ROOT" ]; then python3 "$TOOLS/lint.py" --content "$1" || return 1; fi
  [ -x "$1/ci/check.sh" ] || { echo "$1 has no executable ci/check.sh" >&2; return 1; }
  (cd "$1" && ci/check.sh)
}

cmd_plan() {
  local f
  case "${1:-list}" in
    new)
      [ -n "${2:-}" ] || die "usage: ./ws plan new <topic> [title]"
      valid_name "$2"; f="plans/${2%-plan}-plan.md"
      [ ! -e "$ROOT/$f" ] || die "$f already exists; edit that plan"
      render "$TOOLS/templates/plan.md" "$ROOT/$f" "TITLE=${3:-$2}" "DATE=$(date +%Y-%m-%d)" || die "write failed"
      echo "$f" ;;
    list)
      for f in "$ROOT"/plans/*-plan.md; do
        [ -e "$f" ] || continue
        echo "$(sed -n 's/^\*\*Status: \(.*\)\*\*.*/\1/p' "$f" | head -1)  plans/$(basename "$f")"
      done ;;
    *) die "unknown action: plan $1" ;;
  esac
}

cmd_adr() {
  [ -n "${1:-}" ] || die "usage: ./ws adr <title>"
  local last id
  last="$(cat "$ROOT/.agent/DECISIONS.md" "$ROOT"/.agent/archive/*.md 2>/dev/null | sed -n 's/^## ADR-0*\([0-9][0-9]*\).*/\1/p' | sort -n | tail -1)"
  id="$(printf '%03d' $(( ${last:-0} + 1 )))"
  printf '\n## ADR-%s: %s (%s, awaiting user confirmation)\n\n- **Context**:\n- **Decision**:\n- **Must not be violated**:\n- **Reconsider when**:\n' "$id" "$1" "$(date +%Y-%m-%d)" >> "$ROOT/.agent/DECISIONS.md"
  echo "Added ADR-${id}. Fill it in, then run ./ws handoff to claim the number"
}

wait_checks() { # <pr> <head sha>: passes only when the repository's own CI ran on this commit and everything passed
  local pr="$1" head="$2" i=0 own=true count n jobs line bad=""
  # Third-party checks often report first. If the repository has workflows, wait for one of those.
  if [ -d .github/workflows ]; then own='(.workflowName // "") != ""'; fi
  count="if .headRefOid == \"$head\" then [.statusCheckRollup[] | select($own)] else [] end"
  # When gh fails it prints nothing. No answer counts as no checks, never as a pass.
  while n="$(gh pr view "$pr" --json headRefOid,statusCheckRollup --jq "$count | length")"; [ "${n:-0}" = 0 ]; do
    i=$((i + 1)); [ $i -le 12 ] || { echo "no CI checks appeared within 2 minutes; no CI does not count as a pass" >&2; return 1; }
    sleep "${WS_POLL_SECONDS:-10}"
  done
  gh pr checks "$pr" --watch --interval 10 || return 1
  # That exits 0 for a cancelled job, and a job that ran out of time counts as cancelled. So read every result.
  jobs="$(gh pr checks "$pr" --json bucket,state,name --jq '.[] | "\(.bucket) \(.state) \(.name)"')" ||
    { echo "could not read the results of the CI checks (this needs gh 2.50 or later)" >&2; return 1; }
  while IFS= read -r line; do
    case "$line" in ""|"pass "*|"skipping "*) ;; *) bad="$bad  ${line#* }"$'\n' ;; esac
  done <<< "$jobs"
  [ -z "$bad" ] || { printf 'CI checks that neither succeeded nor were skipped:\n%s' "$bad" >&2; return 1; }
  # Skipped jobs are not failures, but a run where everything was skipped proves nothing.
  n="$(gh pr view "$pr" --json headRefOid,statusCheckRollup --jq "$count | map(select((.conclusion // .state) == \"SUCCESS\")) | length")"
  if [ "${n:-0}" = 0 ]; then
    echo "no CI check succeeded on $head" >&2; return 1
  fi
}

merge_pr() { # <pr> <head sha>
  local trunk
  trunk="$(trunk_of .)"
  # The trunk may have moved while CI ran.
  git fetch -q origin "+refs/heads/$trunk:refs/remotes/origin/$trunk" "refs/pull/$1/head" || die "fetch failed"
  git merge-base --is-ancestor "origin/$trunk" "$2" ||
    die "PR #$1 does not contain the latest ${trunk}: run git merge origin/$trunk in the task, then ./ws ship again"
  gh pr merge "$1" --squash --match-head-commit "$2" || die "merge failed"
  [ "$(gh pr view "$1" --json state --jq .state)" = MERGED ] || die "PR #$1 is not merged yet; check it on GitHub"
  echo "Merged PR #$1"
}

cmd_ship() {
  { [ $# -eq 4 ] || { [ $# -eq 5 ] && [ "$5" = --no-merge ]; }; } && [ -f "$4" ] ||
    die "usage: ./ws ship <project> <task> <title> <body-file> [--no-merge]"
  local project="$1" title="$3" body trunk br pr head
  body="$(cd "$(dirname "$4")" && pwd)/$(basename "$4")"
  find_task "$1" "$2"; cd "$DIR" || exit 1
  br="$(branch_of .)"; trunk="$(trunk_of .)"
  case "$br" in "$trunk"|"(detached)") die "the task directory is not on a task branch" ;; esac
  [ -z "$(git status --porcelain)" ] || die "there are uncommitted changes; commit them first"
  git fetch -q origin || die "fetch failed"
  git merge-base --is-ancestor "origin/$trunk" HEAD || die "the branch does not contain the latest ${trunk}: run git merge origin/$trunk first"
  [ -n "$(git diff --name-only "origin/$trunk...HEAD")" ] || die "nothing to merge"
  check_repo "$DIR" || die "local checks failed, nothing was pushed"
  [ -z "$(git status --porcelain)" ] || die "the checks changed files; commit them and retry"
  head="$(git rev-parse HEAD)"
  git push -q -u origin "$br" || die "push failed"
  pr="$(gh pr list --head "$br" --state open --json number --jq '.[0].number // empty')" || die "could not query the PR"
  if [ -z "$pr" ]; then
    gh pr create --base "$trunk" --head "$br" --title "$title" --body-file "$body" || die "could not open the PR"
    pr="$(gh pr view "$br" --json number --jq .number)" || die "could not query the PR"
  else gh pr edit "$pr" --title "$title" --body-file "$body" >/dev/null || die "could not update the PR"; fi
  wait_checks "$pr" "$head" || die "CI for PR #$pr did not pass, not merging"
  if [ "${5:-}" = --no-merge ]; then echo "CI for PR #$pr passed; left open. To merge it, run: ./ws merge $project $pr"; return; fi
  merge_pr "$pr" "$head"
}

cmd_merge() {
  [ $# -eq 2 ] && printf '%s' "$2" | grep -Eq '^[0-9]+$' || die "usage: ./ws merge <project> <pr>"
  local head state trunk
  find_project "$1"; cd "$DIR" || exit 1
  trunk="$(trunk_of .)"
  state="$(gh pr view "$2" --json state,baseRefName --jq '.state + " " + .baseRefName')" || die "PR #$2 not found"
  [ "$state" = "OPEN $trunk" ] || die "PR #$2 is not an open PR into ${trunk}: $state"
  head="$(gh pr view "$2" --json headRefOid --jq .headRefOid)" || die "could not query the PR"
  wait_checks "$2" "$head" || die "CI did not pass, not merging"
  merge_pr "$2" "$head"
}

cmd_handoff() {
  cd "$ROOT" || exit 1
  local p present="" outside
  [ "$(branch_of .)" = main ] || die "run handoff on main in the main workspace directory, not in a task worktree"
  for p in $HANDOFF_PATHS; do [ -e "$p" ] && present="$present $p"; done
  # shellcheck disable=SC2086
  outside="$(git status --porcelain -uno -- . $(for p in $present; do printf ':(exclude)%s ' "$p"; done))"
  [ -z "$outside" ] || die "the main directory has changes outside the handoff files; move them to a task worktree (./ws task new workspace <task>):
$outside"
  python3 "$TOOLS/lint.py" || die "checks failed, nothing was committed"
  # shellcheck disable=SC2086
  git add -A -- $present || die "git add failed"
  if git diff --cached --quiet; then echo "No changes in the handoff files"
  else git commit -q -m "${1:-Handoff from $(session_name)}" || die "commit failed"; fi
  git remote get-url origin >/dev/null 2>&1 || die "committed, but there is no origin to push to"
  git pull -q --rebase origin main || die "rebase conflict: keep both sides, run git rebase --continue, then retry"
  git push -q origin main || die "push failed; run the command again"
  echo "Pushed $(git log -1 --format='%h %s')"
}

cmd_upgrade() {
  local src tmp
  src="$(head -1 "$ROOT/.agent/TEMPLATE_SOURCE" 2>/dev/null)"
  [ -n "$src" ] || die ".agent/TEMPLATE_SOURCE is missing"
  [ -z "$(git -C "$ROOT" status --porcelain)" ] || die "commit your changes before upgrading"
  tmp="$(mktemp -d)"
  if git clone -q --depth 1 "$src" "$tmp/template" && python3 "$tmp/template/tools/workspace/upgrade.py" "$tmp/template" "$ROOT"; then
    rm -rf "$tmp"; git -C "$ROOT" status --short
    echo "Files updated, nothing committed. Review git diff and run ./ws check before committing."
  else rm -rf "$tmp"; die "upgrade failed"; fi
}

main() {
  local cmd="${1:-}"; [ $# -gt 0 ] && shift
  case "$cmd" in
    init|new|add|sync|brief|status|task|check|ship|merge|plan|adr|handoff|upgrade) "cmd_$cmd" "$@" ;;
    ""|-h|--help|help) usage ;;
    *) usage; exit 2 ;;
  esac
}
# Keep on one line: `upgrade` replaces this file while bash is still reading it.
main "$@"; exit $?
