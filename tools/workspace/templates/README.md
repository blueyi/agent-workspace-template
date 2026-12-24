# {{PROJECT}}

（一句话说明）

这里是 Agent 工作目录，不含项目代码。

## 开始

```bash
./ws sync                      # 克隆或更新全部项目，打印进度
./ws task new <项目> <任务>    # 新建独立 worktree
./ws check <项目> <任务>       # 运行该项目的检查
```

| 位置 | 内容 |
|---|---|
| `projects/` | 各项目的独立仓库，登记在 `repos.list` |
| `plans/` | 方案与进度 |
| `.agent/` | 交接单、决策、偶发失败台账 |
| `AGENTS.md` | Agent 工作规则 |
| `docs/workflow.md` | 日常流程 |

全部命令见 `./ws help`。
