# Project Overview

## 项目定位

知枢是面向个人资料学习场景的本地知识库与证据化问答系统。当前产品主线是把真实资料导入到 `space / kb` 作用域内，完成解析、切分、索引、检索和带 citation 的问答。

## 项目目标

- 让用户围绕一个 `space` 管理多份资料和一个或多个 `kb`。
- 支持 PDF、Markdown、网页资料进入统一的 `NormalizedDocument -> blocks -> chunks` 中间表示。
- 用 embedding 和 Milvus 建索引，并提供检索预览与 grounded chat。
- 在会话中保存 messages、summary、tool traces，为后续资料型 AgentLoop 打基础。

## 非目标

- 不做通用聊天机器人。
- 不做开放式多工具 agent 平台。
- 不做无边界 autonomous loop。
- 不把旧 `topic memory / report` 体系直接换名复活。
- 不用 mock、toy string 或硬编码结果证明业务质量。

## 核心用户流程

```text
创建 Space
-> 使用默认 KB
-> 导入资料
-> parse / normalize / chunk
-> embedding / index
-> retrieve-preview 检查证据
-> space chat 基于证据回答
-> 保存 session / messages / tool traces
```

## 简历 / 展示价值

知枢适合展示的是资料型系统工程能力，而不是“套一个 RAG demo”：

- 资料摄入链路可检查，有 `document.md`、`blocks.jsonl`、`chunks.jsonl` 中间产物。
- retrieval 不只返回答案，还保留 hit、score、section、anchor 等调试信息。
- chat 不是裸 LLM，对话结果与 citations、tool traces、session state 绑定。
- 后续 agent 能力有明确边界：围绕资料学习，不扩成通用工具系统。

## 与普通 RAG 项目的区别

普通 RAG 往往只关注“上传文件后问答”。知枢当前更关注：

- parser / chunk / citation 的可追溯性。
- `space -> kb -> source/job/session` 的作用域边界。
- 检索和回答过程的调试能力。
- 多轮资料学习上下文，而不是一次性问答。

## 为什么是资料型 Agent 系统

代码中已经存在 `ControlledAgentLoop`、`AgentToolRegistry`、`RetrieveKnowledgeTool`、`ContextBuilder`。当前 agent 只允许受控地使用资料检索工具，并把工具调用结果写入 chat turn。它不是通用 agent，而是以资料证据、session state 和可回放 tool trace 为核心的资料型 agent 基线。

## 当前最重要的产品边界

当前只应优先保证：

```text
真实资料上传/导入 -> 自动入库 -> 可解释检索 -> 证据化多轮问答
```

memory、report、复杂 planner 和多工具编排都应排在核心链路稳定之后。
