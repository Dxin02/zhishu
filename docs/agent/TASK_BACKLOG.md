# Task Backlog

## Done: RAG / Milvus / storage schema baseline

本轮已完成：

- `space / kb / source / chunk` 主 schema 收口。
- public API / frontend / retrieval payload 去除 `topic_id` 干扰。
- `topic_id` 只保留在低层兼容旧 chunk/Milvus 字段。
- fresh MinerU ingest + Milvus hybrid retrieval baseline 已固定。

验证：

- focused tests: `41 passed in 0.96s`
- latest Milvus artifact: `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`

## Next: 做稳 chat session 多轮上下文

背景：

space chat 已有 session、messages、summary、tool traces，但真实多轮上下文未验证。

应该做：

- 使用已固定的 Milvus baseline 跑真实 `evaluation/chat.py`。
- 固定一个 `session_id` 连续问 2-3 轮。
- 检查 messages、summary、tool traces、citations 是否完整落盘。
- 检查第二轮是否能承接上一轮上下文。

不做：

- 不新增 memory。
- 不新增 planner / 多工具系统。
- 不优化 RAG / parser / chunk。

验收标准：

- 续用 `session_id` 后能恢复 history。
- 资料型问题会调用 retrieve tool。
- 回答有 citations，并能追溯到 chunk/source。
- tool trace 可回放 retrieval arguments 和 citations。

## Later: frontend build/API 对齐

应该做：

- 安装或确认前端依赖。
- 跑 `npm --workspace apps/web run build`。
- 修复 API 类型或调用不一致。

不做：

- 不重设计 UI。
- 不做后端新功能。

## Later: 当前主线 pytest allowlist

应该做：

- 整理一条当前主线 focused pytest 命令。
- 标记全量 pytest 中不属于当前主线或环境缺失的失败项。

## Later: space memory

前提：

- chat session 多轮上下文稳定后再做。

要求：

- 不复活旧 topic memory。
- 明确 memory 与 session summary 的边界。

## Later: citation-backed report

前提：

- chat / citation 稳定后再做。

要求：

- report 必须基于 source/chunk/citation。
- 不做 LLM 自由总结式报告。
