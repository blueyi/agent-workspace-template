# agent-workspace-template

Agent 工作目录的模板，用来带多个编码 Agent 做项目：规则、方案、交接、并行隔离和合并检查都已配好。适用于 Claude Code、Codex、Antigravity 等能读 `AGENTS.md` 的工具。

## 结构

```
<工作区>/                 ← 由本模板创建，一个仓库
├── AGENTS.md  plans/  .agent/  ws      规则、方案、交接、工具
├── repos.list                          项目登记表
└── projects/
    ├── app/              ← 独立仓库，GitHub 上有自己的代码库
    └── lib/              ← 独立仓库，GitHub 上有自己的代码库
```

工作区不包含项目代码，只登记项目仓库的地址；换机器时 `./ws sync` 会把它们全部克隆回来。

## 建一个新工作区

这是 GitHub **模板仓库**，不要 fork：GitHub 不允许把自己的仓库 fork 到同一个账号，而且 fork 会带上模板的全部历史。

```bash
gh repo create <工作区名> --private --template blueyi/agent-workspace-template --clone
cd <工作区名>
./ws init <工作区名>      # 第二个参数可以指定会话名，默认取主机名
git add -A && git commit -m "Initialise workspace" && git push

./ws new <项目>           # 建 projects/<项目>/ 和同名 GitHub 私有仓库
./ws add <仓库地址>       # 或者接入已有的仓库
./ws handoff              # 推送项目登记
```

然后：

1. 填工作区 `AGENTS.md` 的“本工作区”一节；
2. 把“填好 `AGENTS.md` 和 `ci/check.sh`”作为每个新项目的第一个任务。填好之前，项目的检查和 CI 会故意失败。

`./ws new` 默认把仓库建在工作区所在的 GitHub 账号或组织下；要换地方或换名字，加第二个参数 `<所有者>/<仓库名>`。

以后改进了模板，在工作区里运行 `./ws upgrade` 取回。它只更新工具和通用规则，不碰方案、交接单、决策和项目仓库。

## 日常

| 时机 | 命令 |
|---|---|
| 开工 | `./ws sync` |
| 新任务 | `./ws plan new <主题>` → 确认 → `./ws task new <项目> <任务>` |
| 检查 | `./ws check <项目> <任务>` |
| 合并 | `./ws ship <项目> <任务> <标题> <正文文件>`，非 T0 批准后 `./ws merge <项目> <PR>` |
| 收尾 | `./ws task done <项目> <任务>`、`./ws handoff "说明"` |

Claude Code 里也可以用 `/start`、`/plan-first`、`/handoff`、`/retro`。

## 目录

| 位置 | 内容 |
|---|---|
| `AGENTS.md` | 规则；模板标记之间的部分由模板维护 |
| `.agent/` | 交接单、决策、偶发失败台账、废弃值清单、T0 路径 |
| `plans/` | 方案与待开发清单 |
| `projects/` | 各项目的独立仓库，不进工作区的 Git |
| `repos.list` | 项目登记表：名字和仓库地址 |
| `tools/workspace/templates/project/` | `./ws new` 生成新项目用的骨架 |
| `docs/agent-practices.md` | 保留了哪些习惯、改掉了哪些、靠什么保证 |
| `docs/workflow.md` | 流程细节、项目怎么拆、常用提示语 |
