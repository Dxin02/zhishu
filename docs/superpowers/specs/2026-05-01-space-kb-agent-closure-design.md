# Space-Scoped Session Agent Design

## Goal

在当前 `space -> kb -> source/job/session` 主线已经收口、PDF RAG 主链可用的前提下，补上一层最小但真实的 agent 能力。

这次设计只解决一个问题：让 `space chat` 从“检索结果 + prompt 包装”升级为“受控的 session-first agent turn”，同时不把项目重新拉回通用 agent 平台或旧 `topic/memory/report` 叙事。

目标结果：

- 保持 `space` 作为唯一工作边界
- 保持 grounded chat 基于真实 retrieval evidence
- 增加 session 级上下文延续能力
- 增加真实 tool call / tool result trace
- 在工具不足时明确说明证据不足，但仍能继续进行有限的、诚实的沟通


## Scope

这一阶段只做最小 agent，不做通用 agent。

明确纳入范围：

- `POST /spaces/{space_id}/chat` 继续作为唯一入口
- `space` 范围内的 session history 持久化
- `space` 范围内的 session summary
- 一个真实工具：`retrieve_knowledge`
- 工具调用与结果留痕
- grounded answer 继续携带 citations

明确不纳入范围：

- 跨 `space` 的共享 memory
- 跨 session 的长期用户画像或长期知识沉淀
- 通用 shell / web / cron / subagent / MCP 工具
- planner / multi-agent / autonomous loop
- 任何为了兼容旧 `topic memory` 体系而保留的抽象


## Product Boundary

这里的 `memory` 只表示 session 级短期记忆，不表示跨会话长期记忆。

本次 memory 的真实内容只有三类：

- session message history
- session summary
- tool call / tool result history

这一定义必须和已经被清理出主链的旧 `topic memory` 严格区分。后续如果需要长期 memory，也必须明确挂在新的 `space` 语义之下，而不是把旧模型换名恢复。


## Current State

当前分支上的 `space chat` 已经具备：

- `space_id` 作为 chat 根入口
- session/message 落盘
- retrieval preview 执行
- citation evidence 注入
- LLM answer 生成

当前分支上的 agent 接缝仍然很薄：

- `ControlledAgentLoop` 还没有真实执行工具
- `AgentToolRegistry` 目前只是工具名列表
- `ContextBuilder` 只负责 prompt 拼接
- session 对模型可恢复使用的上下文仍然只有当轮 query 和 citations

因此下一阶段的重点不是继续强化 prompt，而是把这层接缝变成一个真的、可测试、可留痕的受控回合执行器。


## Design Principles

### Keep Space As The Hard Boundary

agent 的所有状态都挂在当前 `space` 下：

- history
- summary
- tool traces
- citations

不允许跨 `space` 共享会话上下文。

### Stay Retrieval-First

agent 不是替代 RAG 主链，而是包裹 RAG 主链。

如果问题需要资料支撑，必须显式走 `retrieve_knowledge`，而不是让模型在无证据状态下“假装检索过”。

### Prefer Explicit State Over Hidden Prompt State

session summary、tool traces、citation usage 都要显式落盘，不能仅仅存在 prompt 拼装代码里。

### Keep The First Loop Small And Deterministic

第一版 loop 不追求复杂规划能力，只追求：

- 是否需要检索
- 检索一次后的 grounded answer
- 资料不足时的诚实降级


## Target Architecture

### API Boundary

HTTP 入口保持不变：

- `POST /spaces/{space_id}/chat`

`space_chat` 的职责升级为：

- 读取 session 元数据与最近 history
- 调用受控 agent turn
- 保存 assistant 消息、tool traces、citations、summary
- 返回最终 answer payload

它不负责：

- 工具注册
- 工具调度策略
- 底层 retrieval 细节实现

### Agent Loop

`ControlledAgentLoop` 升级为真正的受控回合执行器。

第一版只支持两类路径：

1. 直接回答
2. 调用一次 `retrieve_knowledge` 后生成 grounded answer

是否允许“无工具直接回答”由上下文类型控制：

- 寒暄、确认、承接上轮语义的问题可直接回答
- 需要资料支撑的问题必须检索

loop 不允许出现：

- 任意自由工具调用
- 无限循环
- 无真实 tool result 的虚假 citation

### Context Builder

`ContextBuilder` 从“拼 prompt”收敛为“组装 bounded agent context”。

输入应包括：

- 当前 user query
- 最近若干轮 session history
- session summary
- 当前允许工具定义
- 如果有工具结果，则带结构化 retrieval evidence

输出应支持至少两类模型调用：

- pre-tool decision call
- post-tool answer call

### Tool Registry

`ToolRegistry` 从字符串列表升级为真实工具注册中心，但第一版只注册一个工具：

- `retrieve_knowledge`

这个工具的责任是：

- 在当前 `space` 范围内执行检索
- 尊重 `kb_ids` / `source_ids` / `top_k`
- 返回结构化结果而不是自由文本

返回结构至少包含：

- rewritten query
- retrieval stats
- selected citations
- optional hit digest


## Session State Model

继续复用当前目录根：

```text
spaces/<space_id>/chat/<session_id>/
```

在此基础上扩展为：

```text
spaces/<space_id>/chat/<session_id>/
  session.json
  messages/
    msg_0001.json
    msg_0002.json
  tool_traces/
    trace_0001.json
    trace_0002.json
```

### session.json

保留现有字段，并新增：

- `summary`
- `summary_updated_at`
- `last_user_message_at`
- `last_assistant_message_at`

可选保留轻量状态：

- `last_grounded`
- `last_retrieval_query`

这里不保存大段 tool result，避免 session 元数据失控膨胀。

### messages

`messages/*.json` 继续作为 user / assistant 消息真相源。

assistant message 的 metadata 建议补充：

- `grounded`
- `citation_count`
- `tool_trace_ids`

如果本轮没有使用工具，也应明确记录 grounded 为 `false` 或 `not_applicable`，避免后续状态歧义。

### tool_traces

每次工具调用单独落盘为一个 trace 文件。

结构至少包括：

- `trace_id`
- `space_id`
- `session_id`
- `tool_name`
- `arguments`
- `result_digest`
- `citations`
- `created_at`

`result_digest` 只保留便于恢复与调试的摘要信息，不直接复制完整大结果。


## Turn Execution Rules

第一版 turn 规则要固定，不能让模型自由发散。

### Step 1: Load Session Context

读取：

- 最近若干条合法消息
- 当前 session summary
- 当前空间限制信息

history 裁剪原则可以参考 `nanobot` 的合法边界处理，但只需要最小版本：

- 尽量从最近一个 user turn 边界开始
- 不让孤立的 tool result 或 assistant 残片成为 history 起点

### Step 2: Decide Whether Retrieval Is Required

如果是以下类型，可不检索直接回答：

- 寒暄
- 简短确认
- 对上轮输出进行格式化或重述

如果是以下类型，必须检索：

- 要求解释资料内容
- 要求总结资料结论
- 要求对资料进行比较、归纳、引用
- 任何明显依赖知识库事实的问题

这个判断可以由模型辅助，但最终规则要由 loop 限制，而不是完全交给模型自由决定。

### Step 3: Execute `retrieve_knowledge`

工具输入受控，至少包含：

- `space_id`
- `session_id`
- `query`
- `kb_ids`
- `source_ids`
- `top_k`

工具输出必须结构化，不能直接返回一段自由文本答案。

成功后同步：

- 生成 `tool_trace`
- 提炼 citations
- 把 citations 带入 post-tool answer context

### Step 4: Generate Final Answer

回答分两种：

1. 证据充足
- 明确基于当前 citations 回答
- 保留 grounded answer 风格
- 返回 citations

2. 证据不足
- 明确说明“当前资料不足以支持这个回答”
- 可以继续给出有限补充判断
- 但必须把证据内结论与超出证据的推断分开

这一步的目标不是让 agent 无限尝试更多工具，而是在当前收敛边界内保持诚实、自然、可继续对话。

### Step 5: Update Session Summary

summary 不是逐字转录，也不是长期知识库。

它只提炼下一轮真正需要的信息，例如：

- 当前对话主题
- 已确认过的资料结论
- 用户最近的关注点

summary 更新策略应保守：

- 可以每轮轻量更新
- 不强制做复杂压缩
- 不能用 summary 替代 citations


## Response Contract

现有 chat API 返回结构可以继续保留：

- `space_id`
- `session_id`
- `query`
- `rewritten_query`
- `answer`
- `grounded`
- `citations`
- `retrieval`

如果本轮发生了工具调用，建议增加：

- `tool_traces`

它至少向调用方暴露：

- `trace_id`
- `tool_name`
- `status`

这样前端即使暂时不重点建设，也能在之后自然接入“本轮做了什么”的可视反馈。


## Relationship To Nanobot

可以参考 `nanobot` 的实现方式，但不能整体搬运其平台能力。

当前值得借鉴的只有三类模式：

- session history 的合法边界裁剪
- summary / history / tool trace 的分层
- tool call / tool result 作为结构化消息留痕

当前不应引入的内容：

- 通用系统工具箱
- cron / shell / spawn / MCP
- dream / long-term memory 沉淀体系
- 面向通用桌面 agent 的复杂 runtime

`zhishu` 的 agent 必须优先服务资料型对话，而不是追求和 `nanobot` 功能对齐。


## Validation Plan

验证必须使用真实数据链路，而不是只看 toy tests。

### Regression Tests

至少补以下回归：

- session history 持久化
- tool trace 落盘
- session summary 更新
- grounded / ungrounded 状态分支
- citations 与 tool trace 绑定关系

### Real Workflow Validation

使用当前真实 PDF space 做多轮对话验证，至少检查：

- 第二轮问题是否能继承上一轮上下文
- 工具调用是否真实发生并可追溯
- citations 是否仍然稳定
- 资料不足时是否明确承认不足

### Artifacts

真实验证产物继续保留在：

```text
.artifacts/runs/<case-name>/
```

本阶段建议新增：

- session snapshot
- tool trace snapshot
- turn manifest


## Risks

### Summary Overreach

如果 session summary 写得过强，模型可能只记住结论，不再回到 citation evidence。

### History Cropping Errors

如果 history 裁剪规则过粗，可能丢掉用户刚刚施加的回答约束。

### Tool Trace Bloat

如果把完整 retrieval result 全量塞进 trace，会让会话目录迅速膨胀。

### False Sense Of Agency

第一版虽然叫 agent，但本质仍然是受控 retrieval assistant。

这是刻意收敛，不是缺陷。只有把这层做实，后续再扩更多工具才有意义。


## Recommendation

下一阶段实现应采用 `session-first controlled agent` 路线：

- 不重做 chat API
- 不引入长期 memory
- 不引入通用工具平台
- 先把 `retrieve_knowledge + session summary + tool trace` 做实

这样能在不破坏当前 PDF RAG 主链的前提下，把项目推进到真正可扩展的 agent 起点。
