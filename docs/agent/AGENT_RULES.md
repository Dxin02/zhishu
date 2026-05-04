# Agent Rules

## 硬规则

- 不允许硬编码样例结果。
- 不允许为了测试通过伪造业务逻辑。
- 不允许跳出当前 TASK 做无关功能。
- 不允许大范围重构无关模块。
- 修改前必须定位真实调用链。
- 修改后必须给出运行命令和验证结果。
- 不确定时必须读代码，不允许猜测。
- 不能把聊天历史当作项目事实。
- 不能把旧设计当成当前状态。
- 每轮结束必须更新 handoff。
- 如果发现新问题，只记录到 backlog，不要擅自扩大当前任务范围。

## 项目事实优先级

1. 当前仓库代码。
2. 当前仓库测试和 artifacts。
3. 当前仓库 docs。
4. 用户本轮明确说明。
5. 历史聊天只能作为线索，不能作为事实。

## 环境规则

- 工作环境是 conda 下的 `zhishu`。
- 本地执行 Python/pytest 统一带 `PYTHONPATH=backend/src:.`。
- 遇到环境、模型、parser、后端选择问题，必须先询问用户。
- 不允许因为方便静默降级到较弱方案。

## 验证规则

- 真实资料验证优先于 mock/toy case。
- 小型单元测试只能做回归保护，不能证明业务质量。
- 如果没有真实数据可验证，先向用户要数据。
- 不能把旧 artifacts 当成 fresh completion evidence。
- 每次声称完成前必须有本轮 fresh 命令输出。

## 范围规则

- 每个 session 只处理一个明确任务。
- 发现无关问题只记录到 `docs/agent/TASK_BACKLOG.md` 或 handoff。
- 不复活旧 `topic` 主线。
- 不把 memory/report/planner 混入 RAG 或 chat 的当前任务。
- 不做通用多工具 agent 平台。

## Skill 路径说明

`zhishu-dev` skill 是本地 Codex 工作台配置，不进入项目提交。

本地可用路径：

```text
.codex/skills/zhishu-dev/SKILL.md
```

项目内可提交的权威上下文是 `docs/agent/`。如果本地 skill 缺失，新 session 仍应先读 `docs/agent/AGENT_RULES.md`、`CURRENT_STATE.md`、`MODULE_STATUS.md`、`TASK_BACKLOG.md` 和最近 handoff。
