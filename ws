#!/usr/bin/env bash
# Workspace tool: sync, handoff, worktrees, plans, ADRs and gated merges.
# Works with the bash 3.2 shipped by macOS: no associative arrays, mapfile or GNU-only flags.
#
#   ./ws init <项目名> [会话名]      从模板建好新仓库后运行一次；会话名默认取主机名
#   ./ws sync                       更新工作区与 repos.list 里的仓库，打印进度卡片和可清理的 worktree
#   ./ws brief                      只打印进度卡片与进行中的方案（不联网）
#   ./ws status                     各仓库与 worktree 的分支、改动
#   ./ws new <子项目>               新建 projects/<子项目>/ 骨架
#   ./ws task new <任务> [仓库]     从最新 origin/main 建 .worktrees/<任务>（仓库指 repos/ 下的名字）
#   ./ws task done <任务> [--keep-branch]   已合入且干净才删除；--keep-branch 只删目录、保留分支
#   ./ws plan new <主题> [标题]     新建 plans/<主题>-plan.md
#   ./ws plan list                  列出全部方案的状态
#   ./ws adr <标题>                 追加一条自动编号的决策
#   ./ws check [路径...]            运行 ci/check.sh
#   ./ws ship <标题> <正文文件>     检查、推送、开 PR、等 CI；T0 自动合并，其余停下等人批准
#   ./ws merge <PR 编号>            负责人批准后合并：再次确认 CI 全绿，并锁定提交
#   ./ws handoff [说明]             检查并推送 .agent/、plans/、repos.list
#   ./ws upgrade                    从模板仓库更新工具与通用规则，只改文件，不提交
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
TOOLS="$ROOT/tools/workspace"
HANDOFF_PATHS=".agent plans repos.list"

die() { echo "ws：$*" >&2; exit 1; }
usage() { sed -n '5,19p' "$ROOT/ws" | sed 's/^# \{0,1\}//'; }
valid_name() { printf '%s' "$1" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]*$' || die "名称只能用字母、数字、点、下划线和连字符：$1"; }
repos() { [ -f "$ROOT/repos.list" ] || return 0; awk '!/^[[:space:]]*#/ && NF >= 2 {print $1, $2}' "$ROOT/repos.list"; }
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
    echo "已建交接单 .agent/handoff/$n.md"
  fi
}

cmd_init() {
  [ $# -ge 1 ] || die "用法：./ws init <项目名> [会话名]"
  valid_name "$1"
  [ -f "$ROOT/.agent/TEMPLATE_SOURCE" ] || die "缺少 .agent/TEMPLATE_SOURCE，不是由模板创建的工作区"
  grep -q '{{PROJECT}}' "$ROOT/AGENTS.md" || die "已经初始化过"
  if [ $# -ge 2 ]; then valid_name "$2"; echo "name=$2" > "$ROOT/.ws.local"; fi
  render "$ROOT/AGENTS.md" "$ROOT/AGENTS.md" "PROJECT=$1" || die "写入 AGENTS.md 失败"
  render "$TOOLS/templates/README.md" "$ROOT/README.md" "PROJECT=$1" || die "写入 README.md 失败"
  setup_local || die "建交接单失败"
  echo "已初始化 ${1}。下一步：补全 AGENTS.md 的“本项目”一节，./ws check，然后提交并推送。"
}

update_repo() { # <dir> <label>
  local dir="$1" label="$2" br
  git -C "$dir" remote get-url origin >/dev/null 2>&1 || { echo "${label}：没有 origin，跳过"; return 0; }
  GIT_TERMINAL_PROMPT=0 git -C "$dir" fetch -q --prune origin || { echo "${label}：fetch 失败，本地可能不是最新"; return 1; }
  br="$(branch_of "$dir")"
  if [ "$br" != main ]; then echo "${label}：在分支 ${br}，只 fetch"; return 0; fi
  if dirty_tracked "$dir"; then echo "${label}：main 上有未提交的改动，只 fetch"; return 1; fi
  git -C "$dir" rev-parse -q --verify origin/main >/dev/null || { echo "${label}：远端还没有 main，跳过"; return 0; }
  git -C "$dir" merge -q --ff-only origin/main 2>/dev/null || { echo "${label}：main 与 origin/main 分叉，需要手动处理"; return 1; }
  echo "${label}：main $(git -C "$dir" log -1 --format='%h %s')"
}

cmd_sync() {
  local rc=0 name url
  setup_local || rc=1
  update_repo "$ROOT" "工作区" || rc=1
  while read -r name url; do
    [ -n "$name" ] || continue
    valid_name "$name"
    if [ -d "$ROOT/repos/$name/.git" ]; then
      update_repo "$ROOT/repos/$name" "$name" || rc=1
    else
      mkdir -p "$ROOT/repos"
      if GIT_TERMINAL_PROMPT=0 git clone -q "$url" "$ROOT/repos/$name" </dev/null; then echo "${name}：已克隆"; else echo "${name}：克隆失败"; rc=1; fi
    fi
  done <<EOF
$(repos)
EOF
  cmd_brief
  stale_tasks
  [ $rc -eq 0 ] || echo "同步未全部完成，先处理上面的提示再开工。" >&2
  return $rc
}

cmd_brief() {
  local f
  echo; echo "== 进度卡片（.agent/handoff/）=="
  for f in "$ROOT"/.agent/handoff/*.md; do
    [ -e "$f" ] || continue
    if [ "$(basename "$f" .md)" = "$(session_name)" ]; then echo "[$(basename "$f" .md)]（本会话）"; else echo "[$(basename "$f" .md)]"; fi
    awk '/^## /{p=($0 ~ /^## 进度卡片/); next} p && NF' "$f"
  done
  echo; echo "== 进行中的方案 =="
  cmd_plan list | grep -v '已完成\|已并入' || true
}

cmd_status() {
  local name url
  echo "工作区：$(git -C "$ROOT" status -sb | head -1)，$(git -C "$ROOT" status --porcelain | wc -l | tr -d ' ') 个文件有改动"
  repos | while read -r name url; do
    if [ -d "$ROOT/repos/$name/.git" ]; then
      echo "${name}：$(git -C "$ROOT/repos/$name" status -sb | head -1)，$(git -C "$ROOT/repos/$name" status --porcelain | wc -l | tr -d ' ') 个文件有改动"
    else echo "${name}：未克隆"; fi
  done
  for_each_task show_task
}

for_each_task() {
  local d
  for d in "$ROOT"/.worktrees/*; do [ -e "$d/.git" ] && "$1" "$d"; done
  return 0
}
show_task() { echo "worktree $(basename "$1")：$(branch_of "$1")，$(git -C "$1" status --porcelain | wc -l | tr -d ' ') 个文件有改动"; }

# Squash merges leave no ancestry, so also accept a merged PR whose head is exactly the local tip.
is_merged() {
  local dir="$1" br tip
  br="$(branch_of "$dir")"; tip="$(git -C "$dir" rev-parse HEAD)"
  # A fresh branch with no commits of its own is not "merged".
  if [ "$tip" = "$(git -C "$dir" config "branch.$br.wsBase" 2>/dev/null)" ]; then return 1; fi
  git -C "$dir" merge-base --is-ancestor HEAD origin/main 2>/dev/null && return 0
  command -v gh >/dev/null 2>&1 || return 1
  (cd "$dir" && gh pr list --head "$br" --state merged --json headRefOid --jq '.[].headRefOid' 2>/dev/null) | grep -Fxq "$tip"
}
stale_one() { if is_merged "$1"; then echo "可清理：./ws task done $(basename "$1")（已合入）"; fi; }
stale_tasks() { for_each_task stale_one; }

cmd_task() {
  local action="${1:-}" name="${2:-}" repo dir base common br
  [ -n "$name" ] || die "用法：./ws task new <任务> [仓库] | done <任务> [--keep-branch]"
  valid_name "$name"; dir="$ROOT/.worktrees/$name"
  case "$action" in
    new)
      repo="$ROOT"
      if [ -n "${3:-}" ]; then valid_name "$3"; repo="$ROOT/repos/$3"; [ -d "$repo/.git" ] || die "没有 repos/${3}，先 ./ws sync"; fi
      [ ! -e "$dir" ] || die "$dir 已存在"
      git -C "$repo" fetch -q origin || die "fetch 失败，不从可能过期的基线建分支"
      git -C "$repo" worktree add -q --no-track -b "task/$name" "$dir" origin/main || die "建 worktree 失败"
      base="$(git -C "$dir" rev-parse HEAD)"
      git -C "$dir" config "branch.task/$name.wsBase" "$base"
      echo "已建 .worktrees/${name}（分支 task/${name}，基于 $(git -C "$dir" log -1 --format=%h)）" ;;
    done)
      [ -e "$dir/.git" ] || die "没有 .worktrees/$name"
      [ -z "$(git -C "$dir" status --porcelain)" ] || die "$name 有未提交的改动，不删除"
      common="$(cd "$dir" && cd "$(git rev-parse --git-common-dir)" && pwd)"
      br="$(branch_of "$dir")"
      git -C "$dir" fetch -q origin 2>/dev/null || true
      if [ "${3:-}" != --keep-branch ] && ! is_merged "$dir"; then
        die "$br 还没合入，不删除；只想删目录、保留分支时加 --keep-branch"
      fi
      git --git-dir="$common" worktree remove "$dir" || die "删除 worktree 失败"
      if [ "${3:-}" = --keep-branch ]; then echo "已删除目录，保留分支 $br"
      else git --git-dir="$common" branch -q -D "$br" && echo "已清理 $name"; fi ;;
    *) die "未知操作：task $action" ;;
  esac
}

cmd_new() {
  [ $# -eq 1 ] || die "用法：./ws new <子项目>"
  valid_name "$1"
  local dir="$ROOT/projects/$1"
  [ ! -e "$dir" ] || die "projects/$1 已存在"
  mkdir -p "$dir/ci"
  render "$TOOLS/templates/project-AGENTS.md" "$dir/AGENTS.md" "NAME=$1" || die "写入失败"
  render "$TOOLS/templates/project-check.sh" "$dir/ci/check.sh" "NAME=$1" || die "写入失败"
  chmod +x "$dir/ci/check.sh"; ln -s AGENTS.md "$dir/CLAUDE.md"
  echo "已建 projects/${1}。先填 AGENTS.md 和 ci/check.sh，没填之前检查会失败。"
}

cmd_plan() {
  local f
  case "${1:-list}" in
    new)
      [ -n "${2:-}" ] || die "用法：./ws plan new <主题> [标题]"
      valid_name "$2"; f="plans/${2%-plan}-plan.md"
      [ ! -e "$ROOT/$f" ] || die "$f 已存在，在原方案上改"
      render "$TOOLS/templates/plan.md" "$ROOT/$f" "TITLE=${3:-$2}" "DATE=$(date +%Y-%m-%d)" || die "写入失败"
      echo "$f" ;;
    list)
      for f in "$ROOT"/plans/*-plan.md; do
        [ -e "$f" ] || continue
        echo "$(sed -n 's/^\*\*状态：\(.*\)\*\*.*/\1/p' "$f" | head -1)  plans/$(basename "$f")"
      done ;;
    *) die "未知操作：plan $1" ;;
  esac
}

cmd_adr() {
  [ -n "${1:-}" ] || die "用法：./ws adr <标题>"
  local last id
  last="$(cat "$ROOT/.agent/DECISIONS.md" "$ROOT"/.agent/archive/*.md 2>/dev/null | sed -n 's/^## ADR-0*\([0-9][0-9]*\).*/\1/p' | sort -n | tail -1)"
  id="$(printf '%03d' $(( ${last:-0} + 1 )))"
  printf '\n## ADR-%s：%s（%s，待用户确认）\n\n- **背景**：\n- **决定**：\n- **不可违背的约束**：\n- **推翻条件**：\n' "$id" "$1" "$(date +%Y-%m-%d)" >> "$ROOT/.agent/DECISIONS.md"
  echo "已追加 ADR-${id}，补全后 ./ws handoff 推送占号"
}

wait_checks() { # <pr>: succeeds only when at least one check exists and all pass
  local pr="$1" i=0
  while [ "$(gh pr view "$pr" --json statusCheckRollup --jq '.statusCheckRollup | length')" = 0 ]; do
    i=$((i + 1)); [ $i -le 12 ] || { echo "2 分钟内没有出现 CI 检查；没有 CI 不算通过" >&2; return 1; }
    sleep 10
  done
  gh pr checks "$pr" --watch --interval 10
}

# T0 patterns come from origin/main, so a PR cannot widen its own fast lane.
is_t0() {
  local rules="$1/rules" files="$1/files"
  git show origin/main:.agent/t0-paths.txt > "$rules" 2>/dev/null || return 1
  git diff --name-only --no-renames origin/main...HEAD > "$files" || return 1
  python3 "$TOOLS/lint.py" --t0 "$rules" "$files"
}

merge_pr() { # <pr> <head sha>
  gh pr merge "$1" --squash --match-head-commit "$2" || die "合并失败"
  [ "$(gh pr view "$1" --json state --jq .state)" = MERGED ] || die "PR #$1 尚未合并，请到页面查看"
  echo "已合并 PR #$1"
}

cmd_ship() {
  [ $# -eq 2 ] && [ -f "$2" ] || die "用法：./ws ship <标题> <正文文件>"
  local title="$1" body top br pr head tmp t0=1
  body="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
  top="$(git rev-parse --show-toplevel)" || die "不在 Git 仓库里"
  cd "$top" || exit 1
  br="$(branch_of .)"
  case "$br" in main|"(detached)") die "请在任务分支上运行（./ws task new）" ;; esac
  [ -z "$(git status --porcelain)" ] || die "有未提交的改动，先提交"
  git fetch -q origin || die "fetch 失败"
  git merge-base --is-ancestor origin/main HEAD || die "分支不含最新 main：先 git merge origin/main"
  [ -n "$(git diff --name-only origin/main...HEAD)" ] || die "没有要合入的改动"
  [ -x ci/check.sh ] || die "仓库没有可执行的 ci/check.sh"
  ci/check.sh || die "本地检查未通过，未推送"
  [ -z "$(git status --porcelain)" ] || die "检查过程改动了文件，提交后重跑"
  head="$(git rev-parse HEAD)"
  git push -q -u origin "$br" || die "推送失败"
  pr="$(gh pr list --head "$br" --state open --json number --jq '.[0].number // empty')" || die "查询 PR 失败"
  if [ -z "$pr" ]; then
    gh pr create --base main --head "$br" --title "$title" --body-file "$body" || die "开 PR 失败"
    pr="$(gh pr view "$br" --json number --jq .number)" || die "查询 PR 失败"
  else gh pr edit "$pr" --title "$title" --body-file "$body" >/dev/null || die "更新 PR 失败"; fi
  wait_checks "$pr" || die "PR #$pr 的 CI 未通过，不合并"
  tmp="$(mktemp -d)"; is_t0 "$tmp" && t0=0; rm -rf "$tmp"
  if [ $t0 -eq 0 ]; then merge_pr "$pr" "$head"; return; fi
  echo "PR #$pr 的 CI 已通过，但不是 T0，等负责人批准。批准后运行：./ws merge $pr"
  return 3
}

cmd_merge() {
  printf '%s' "${1:-}" | grep -Eq '^[0-9]+$' || die "用法：./ws merge <PR 编号>"
  local head
  head="$(gh pr view "$1" --json headRefOid --jq .headRefOid)" || die "找不到 PR #$1"
  wait_checks "$1" || die "CI 未通过，不合并"
  merge_pr "$1" "$head"
}

cmd_handoff() {
  cd "$ROOT" || exit 1
  local p present="" outside
  [ "$(branch_of .)" = main ] || die "交接在工作区主目录的 main 上做，不在任务 worktree 里做"
  for p in $HANDOFF_PATHS; do [ -e "$p" ] && present="$present $p"; done
  # shellcheck disable=SC2086
  outside="$(git status --porcelain -uno -- . $(for p in $present; do printf ':(exclude)%s ' "$p"; done))"
  [ -z "$outside" ] || die "主目录有交接文件以外的改动，先移到任务 worktree：
$outside"
  python3 "$TOOLS/lint.py" || die "检查未通过，未提交"
  # shellcheck disable=SC2086
  git add -A -- $present || die "git add 失败"
  if git diff --cached --quiet; then echo "交接文件没有改动"
  else git commit -q -m "${1:-Handoff from $(session_name)}" || die "提交失败"; fi
  git remote get-url origin >/dev/null 2>&1 || die "已提交，但没有 origin，未推送"
  git pull -q --rebase origin main || die "rebase 冲突：保留双方内容，git rebase --continue 后重跑"
  git push -q origin main || die "推送失败，重跑即可"
  echo "已推送 $(git log -1 --format='%h %s')"
}

cmd_upgrade() {
  local src tmp
  src="$(head -1 "$ROOT/.agent/TEMPLATE_SOURCE" 2>/dev/null)"
  [ -n "$src" ] || die "缺少 .agent/TEMPLATE_SOURCE"
  [ -z "$(git -C "$ROOT" status --porcelain)" ] || die "先提交现有改动，再升级"
  tmp="$(mktemp -d)"
  if git clone -q --depth 1 "$src" "$tmp/template" && python3 "$tmp/template/tools/workspace/upgrade.py" "$tmp/template" "$ROOT"; then
    rm -rf "$tmp"; git -C "$ROOT" status --short
    echo "已更新文件，未提交。看过 git diff、./ws check 通过后再提交。"
  else rm -rf "$tmp"; die "升级失败"; fi
}

main() {
  local cmd="${1:-}"; [ $# -gt 0 ] && shift
  case "$cmd" in
    init|sync|brief|status|new|task|plan|adr|ship|merge|handoff|upgrade) "cmd_$cmd" "$@" ;;
    check) "$ROOT/ci/check.sh" "$@" ;;
    ""|-h|--help|help) usage ;;
    *) usage; exit 2 ;;
  esac
}
# Keep on one line: `upgrade` replaces this file while bash is still reading it.
main "$@"; exit $?
