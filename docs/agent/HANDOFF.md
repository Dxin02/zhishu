# Handoff

## 本轮目标

把单个 chat session 做得更工程化、更稳：包括 session 消息管理、结构化 session summary、追问检索、citation 选择与可追溯性；不做跨 session memory、report、planner 或前端。

## 本轮修改

- 新增结构化 `SessionSummary`，字段包含 `topic / user_goal / current_focus / known_facts / open_questions / active_entities / active_sources / last_discussed_sections`。
- `chat_in_space()` 进入 agent 前会构造 `SessionContext`，使用有界 history 窗口，而不是把全量历史直接传给 agent。
- `ControlledAgentLoop` 使用结构化 summary 更新 session 状态；资料型追问优先使用上一轮用户问题做 retrieval query 承接。
- 如果追问已有上一轮用户问题，不再额外拼接 summary hint，避免噪声 summary 稀释当前检索关键词。
- `ContextBuilder` 会把结构化 summary 渲染成面向模型的可读摘要，而不是直接塞 JSON。
- citation 选择不再只是简单取前几条：
  - 过滤 `Acknowledgements / References` 和安装/下载类噪声。
  - 对当前 query 的关键词、数字/对比问题、`speedup / EAGLE` 等信号加权。
  - citation snippet 使用完整 chunk text 的较长截断，确保答案里的数字能从返回 citations 复查。
- `evaluation/chat.py` 每次真实验收写出 `session.json`，包含 session、messages、tool_traces。
- FileStore 恢复 chat session 时保留 `summary_updated_at / last_user_message_at / last_assistant_message_at`。

## 修改文件

- `src/zhishu/application/chat/session_summary.py`
- `src/zhishu/application/chat/space_chat.py`
- `src/zhishu/application/agent/orchestrator.py`
- `src/zhishu/application/agent/tools.py`
- `src/zhishu/application/agent/context_builder.py`
- `src/zhishu/infrastructure/storage/file_store.py`
- `evaluation/chat.py`
- `.gitignore`
- `tests/test_session_summary.py`
- `tests/test_controlled_agent_loop.py`
- `tests/test_file_store_space_kb.py`

## 已验证

主线 focused tests：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. pytest tests/test_retrieval_preview.py tests/test_space_chat_api.py tests/test_controlled_agent_loop.py tests/test_sources_api.py tests/test_file_store_space_kb.py tests/test_backend_cleanup.py tests/test_indexing.py tests/test_milvus_adapter.py tests/test_session_summary.py -q
```

结果：

```text
52 passed in 1.01s
```

真实 Milvus/OpenAI 多轮 chat：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. python evaluation/chat.py --manifest .artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json --mode milvus --llm openai --session-id eval_chat_session_engineered2_20260503 --name chat-session-engineered2-20260503 --query "What problem does DFlash solve?" --query "How does it use diffusion models for drafting?" --query "That method you just described: what speedup does it report compared with EAGLE-3?"
```

结果：

```text
运行目录: .artifacts/runs/20260503-144841-chat-session-engineered2-20260503
messages: 6
tool_traces: 3
summary_schema: zhishu.session_summary.v1
summary_topic: DFlash
turn3 retrieval query uses Previous user question only
turn3 citations include chunk_src_67c889577f5b_015 / 5.1 Instruct Models
answer 2.4x / 2.2x both appear in returned citation snippets
grounded: True
```

## 未验证

- 未跑全量 pytest。
- 未重新跑 parser/MinerU ingest。
- 未跑多 kb / 多 source 的真实 Milvus chat baseline。
- 前端 build 未验证。

## 未解决问题

- `SessionSummary` 仍是规则式抽取和压缩，只能作为过渡实现；后续应参考 `../nanobot/nanobot/agent/memory.py` 的 LLM session compaction，以及 `../nanobot/nanobot/knowledge/topic_memory.py` 的 evidence -> structured JSON 模式，把 summary 更新改为 LLM 结构化总结。
- citation rerank 是工程化启发式，只适合当前单文档过渡；业界常见做法是先 hybrid recall 取较大候选集，再用 cross-encoder reranker 或 LLM judge 做 query-document 成对排序，最后裁剪进入 prompt。`../nanobot/docs/zhishu-qa-handbook.md` 也记录了后续接 `bge-reranker-v2-m3` 的方向。
- 当前真实 baseline 仍只覆盖单 kb / 单 source / DFlash 论文。

## 影响范围

- 影响单 session chat 的 history 选择、summary 状态、retrieval query、prompt summary、citation selection、evaluation artifact。
- 不影响 parser、chunk 生成、Milvus schema/indexing、frontend、report、跨 session memory。

## 下一步建议

1. 下一轮按用户要求先做前后端最小演示：删减前端无用功能，只保留基础展示闭环。
2. 再回到 chat：把 session summary 从规则式过渡实现升级为 LLM 结构化总结。
3. 再做 citation/rerank：从启发式 citation rerank 升级为真实 reranker 或 LLM judge，并跑多 kb / 多 source baseline。

## 给下一个 session 的启动提示词

```text
你正在接手知枢项目的新 session。请使用 zhishu-dev skill，并遵守 karpathy-guidelines。

先读：
- docs/agent/AGENT_RULES.md
- docs/agent/CURRENT_STATE.md
- docs/agent/MODULE_STATUS.md
- docs/agent/TASK_BACKLOG.md
- docs/agent/HANDOFF.md

当前单 session chat 已完成结构化 summary、bounded history、追问检索和 citation 选择的工程化加固。最新真实 baseline：
- .artifacts/runs/20260503-144841-chat-session-engineered2-20260503

下一轮按用户最新要求做前后端最小演示：删减前端无用功能，只保留基础展示闭环。不要重新做 parser/RAG schema/report；chat 后续要把规则式 SessionSummary 升级为 LLM 结构化总结，并参考 ../nanobot 的 session compaction/topic memory 实现。
```
