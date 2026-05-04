# Handoff

## 本轮目标

整理并固定当前 `Chat-first` 前端/文档状态，作为进入后端阶段前的一版基线提交。

## 本轮修改

- 更新 `README.md`
  - 补齐当前真实启动方式：`scripts/dev_api.py`、`npm run web:dev`
  - 补齐固定端口与常见排障说明
  - 记录当前真实交互路径：无资料直聊 -> 创建 space -> 输入栏上传 PDF -> 资料库查看 -> grounded chat
- 更新 `docs/agent/CURRENT_STATE.md`
  - 记录前端 `Chat-first` 工作台已基本可演示
  - 修正文档中过时的 citation 描述：现在是默认折叠、弱化展示、随 session restore 持久化
  - 把下一步优先级切到后端 `space` 级资料概览能力
- 更新 `docs/agent/MODULE_STATUS.md`
  - 明确前端当前状态和 citation 当前真实行为
  - 明确后端当前缺的是 source-level catalog / corpus overview，而不是前端连通性
- 更新 `docs/agent/TASK_BACKLOG.md`
  - 新增后端主线 backlog：`list_space_sources / describe_space_catalog`
  - 明确多 source / 多 session baseline 是接下来的后端重点
- 更新 `docs/agent/HANDOFF.md`
  - 收口为当前阶段基线和后端下一步建议

## 修改文件

- `README.md`
- `docs/agent/CURRENT_STATE.md`
- `docs/agent/MODULE_STATUS.md`
- `docs/agent/TASK_BACKLOG.md`
- `docs/agent/HANDOFF.md`

## 已验证

后端 targeted pytest：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. pytest tests/test_controlled_agent_loop.py::test_select_citations_preserves_media_metadata_for_chat_preview tests/test_space_chat_api.py::test_chat_in_space_persists_citations_for_session_restore -q
```

结果：

```text
2 passed
```

前端 build：

```bash
npm --workspace apps/web run build
```

结果：

```text
build passed
```

前端 targeted tests：

```bash
npm --workspace apps/web run test -- --run src/chat/renderMessage.test.ts src/api/client.test.ts
```

结果：

```text
tests passed
```

## 未验证

- 未跑全量 pytest。
- 未跑真实浏览器点击级别 smoke。
- 未做新的真实多 source / 多 session 后端 baseline。

## 未解决问题

- 当前后端对“知识库里有什么内容”这类 corpus-level 问题回答可能不完整。
- 根因不是前端，而是 agent 主工具仍偏向 chunk retrieval，没有 source-level 目录概览能力。
- 多 source / 多 session 长时使用还没有跑真实 baseline。

## 影响范围

- 本轮主要影响文档、handoff 和阶段状态描述。
- 不引入新的 parser/RAG schema/report/memory 设计。

## 下一步建议

1. 先做后端 `space` 级资料概览能力，不要继续优先打磨前端。
2. 推荐新增 `list_space_sources` / `describe_space_catalog` 一类能力，并让 chat 对资料目录型问题优先走这条链路。
3. 然后准备真实多 source / 多 session 数据，验证概览回答、session 隔离和 source 区分。
4. 再往后再评估是否把规则式 `SessionSummary` 升级为 LLM 结构化总结。

## 给下一个 session 的启动提示词

```text
你正在接手知枢项目的新 session。请使用 zhishu-dev skill，并遵守 karpathy-guidelines。

先读：
- docs/agent/AGENT_RULES.md
- docs/agent/CURRENT_STATE.md
- docs/agent/MODULE_STATUS.md
- docs/agent/TASK_BACKLOG.md
- docs/agent/HANDOFF.md

当前前端 `Chat-first` 工作台已基本成型，不要再优先做零碎 UI 修补。真实重点转到后端。

当前真实前端状态：
- 默认先进入无资料直聊
- 创建 space 后在聊天输入栏左侧上传 PDF
- 资料库单独页面查看 source 状态和 retrieval preview
- grounded chat citations 默认折叠
- citation 不再跳转资料页
- citation 会随 session restore 一起恢复

当前已完成：
- 单 session chat 的结构化 summary、bounded history、追问检索和 citation 选择工程化加固
- chat-side citations payload 持久化
- media asset serving
- 前端 chat/library 基本演示闭环

当前真实 baseline：
- `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`

下一轮先做后端：
- 解决“知识库里有什么内容”回答不全
- 设计 `list_space_sources` / `describe_space_catalog` 之类的 source-level tool
- 跑真实多 source / 多 session baseline

不要重新做 parser/RAG schema/report；chat 后续再把规则式 SessionSummary 升级为 LLM 结构化总结，并参考 ../nanobot 的 session compaction/topic memory 实现。
```
