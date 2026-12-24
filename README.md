# agent-workspace-template

一个人带多个编码 Agent 做项目的起始仓库：规则、方案、交接、并行隔离和合并检查都已配好。适用于 Claude Code、Codex、Antigravity 等能读 `AGENTS.md` 的工具。

## 用它开新项目

这是 GitHub **模板仓库**，不要 fork：GitHub 不允许把自己的仓库 fork 到同一个账号，而且 fork 会带上模板的全部历史。

```bash
gh repo create <项目名> --private --template blueyi/agent-workspace-template --clone
cd <项目名>
./ws init <项目名>        # 第二个参数可以指定会话名，默认取主机名
./ws new <子项目>         # 建 projects/<子项目>/
```

然后：

1. 填 `AGENTS.md` 的“本项目”一节；
2. 填 `projects/<子项目>/ci/check.sh`，没填之前检查会故意失败；
3. `./ws check` 通过后提交并推送。
4. 打开“合并后自动删分支”（模板不会带过去）：`gh repo edit --delete-branch-on-merge`。

以后改进了模板，在项目里运行 `./ws upgrade` 取回。它只更新工具和通用规则，不碰方案、交接单、决策和代码。

## 日常

| 时机 | 命令 |
|---|---|
| 开工 | `./ws sync` |
| 新任务 | `./ws plan new <主题>` → 确认 → `./ws task new <任务>` |
| 合并 | `./ws ship <标题> <正文文件>`，非 T0 批准后 `./ws merge <PR>` |
| 收尾 | `./ws task done <任务>`、`./ws handoff "说明"` |

Claude Code 里也可以用 `/start`、`/plan-first`、`/handoff`、`/retro`。

## 目录

| 位置 | 内容 |
|---|---|
| `AGENTS.md` | 规则；模板标记之间的部分由模板维护 |
| `.agent/` | 交接单、决策、偶发失败台账、废弃值清单、T0 路径 |
| `plans/` | 方案与待开发清单 |
| `projects/` | 子项目，默认放这里 |
| `repos.list` | 需要独立仓库时才用，克隆到 `repos/` |
| `docs/agent-practices.md` | 保留了哪些习惯、改掉了哪些、靠什么保证 |
| `docs/workflow.md` | 流程细节、单仓与多仓的选择、常用提示语 |
