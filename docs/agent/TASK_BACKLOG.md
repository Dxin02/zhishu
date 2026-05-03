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

## Done: 做稳 chat session 多轮上下文

本轮已完成：

- 使用已固定 Milvus baseline 跑通真实 `evaluation/chat.py` 多轮 session。
- 固定 `session_id` 连续 3 轮，确认 messages、summary、tool traces、citations 落盘。
- 追问 retrieval query 会带上一轮用户问题，支持 `it / that method` 这类多轮承接。
- citation snippet 与模型可见证据对齐，第三轮答案中的 `2.4x / 2.2x` 能追溯到返回 citation。
- 单 session 已升级结构化 summary、bounded history、citation 启发式 rerank，不再是简单拼接和 top-k demo 策略。

验证：

- focused tests: `52 passed in 1.01s`
- latest chat artifact: `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`

仍不做：

- 不新增 memory。
- 不新增 planner / 多工具系统。
- 不优化 RAG / parser / chunk。

残余风险：

- summary 是规则式结构化抽取，不是真正的跨 session memory。
- 多 kb / 多 source 的真实 chat baseline 还没有单独跑。

## Next: 前后端最小演示闭环

背景：

用户最新要求下一轮先做可演示的前后端基础闭环，并删减前端无用功能，不继续堆复杂功能。

应该做：

- 先读当前 API routes 和 `apps/web` 实际页面，确认哪些入口仍可用。
- 保留最基础的 source/space/chat 展示闭环。
- 删除或隐藏当前阶段没有真实后端支撑的前端功能入口。
- 跑前端 build 或明确依赖缺失；如缺依赖，按项目规则先确认安装方式。
- 用真实后端/API 做 smoke，不用 mock 代替演示验收。

不做：

- 不新增 report/memory/planner。
- 不重设计 UI。
- 不改 parser/RAG schema。

## Later: LLM session summary

背景：

当前 `SessionSummary` 是规则式抽取，只能作为过渡；用户明确指出单靠规则无法覆盖定制化文档上下文，LLM 调用不是成本问题。

应该做：

- 参考 `../nanobot/nanobot/agent/memory.py` 的 session compaction：LLM 总结旧消息，保留最近 live suffix。
- 参考 `../nanobot/nanobot/knowledge/topic_memory.py` 的 evidence -> structured JSON 输出方式。
- 将单 session summary 更新改为 LLM 结构化总结，保留 `zhishu.session_summary.v1` schema 或明确升级 schema。
- 保留 bounded recent history，summary 只做压缩上下文，不替代 tool traces 和可审计消息。

不做：

- 不扩展成跨 session memory。
- 不复活旧 topic memory。

## Later: 真实 reranker / citation selection

背景：

当前 citation rerank 是启发式过渡实现。

应该做：

- Hybrid recall 取较大候选集。
- 用 cross-encoder reranker 或 LLM judge 做 query-document 成对排序。
- citation 最终选择基于 reranked evidence，再做 source/chunk/section 去重和 prompt token 裁剪。
- 候选模型方向可参考 `../nanobot/docs/zhishu-qa-handbook.md` 中的 `bge-reranker-v2-m3`。
- 用真实多 kb / 多 source chat baseline 验证 citation precision 与 unsupported claim。

## Later: 多 kb / 多 source 的真实 chat baseline

前提：

- 当前单 kb / 单 source DFlash baseline 已稳定。

应该做：

- 准备真实多 kb 或多 source 数据，不使用 mock milestone 替代。
- 固定一个 `session_id` 连续问 2-3 轮，覆盖跨 source 引用和追问。
- 检查 citation 是否能区分 source/chunk/section。
- 检查 structured summary 的 `active_sources / last_discussed_sections` 是否不会互相污染。

不做：

- 不新增 memory。
- 不新增 report/planner。
- 不做 parser/RAG schema 重构。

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
