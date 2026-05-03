# Module Status

## ingest / parser

状态：可用 baseline 已固定。

关键点：

- Markdown/Web/PDF 导入代码存在。
- PDF baseline 走本地 MinerU service，已用真实论文 PDF 跑通。
- 当前不做 parser/MinerU 优化。

风险：

- fresh PDF parse 依赖本地 MinerU service 在线。
- README 运行说明可能仍有旧路径，需要另开任务处理。

## chunk / index / Milvus

状态：本轮主线任务已收口。

关键点：

- 主 schema 是 `space_id / kb_id / source_id / chunk_id`。
- `topic_id` 仅在低层兼容旧 chunk/Milvus 字段时出现。
- Indexing 主接口使用 `kb_id`，Milvus collection 按 kb 拆分。
- 最新真实 Milvus baseline：`.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`。

风险：

- 多 kb / 多 source 的真实 Milvus baseline 还没有单独跑。
- `topic_id` 兼容字段仍存在于 domain/Milvus 低层，不应在新业务代码中继续扩散。

## retrieval / citation

状态：可继续支持 chat/session 开发，chat citation 选择已加固。

关键点：

- 主路径是 Milvus hybrid。
- `auto` 可 fallback 到 lexical，但要求 Milvus 时不能静默降级。
- public retrieval 输出已确认不包含 `topic_id`。
- chat citation 选择会过滤 references/setup 噪声，并对当前 query 的关键词、数字/对比问题、`speedup / EAGLE` 等信号加权。

风险：

- 泛问在当前 baseline 下仍可能优先命中实验段。
- citation rerank 仍是启发式，不是学习排序模型。

## chat / session

状态：单 session 已完成工程化加固 baseline。

关键文件：

- `src/zhishu/api/routes/chat.py`
- `src/zhishu/application/chat/space_chat.py`
- `src/zhishu/application/agent/orchestrator.py`
- `src/zhishu/application/agent/tools.py`
- `src/zhishu/infrastructure/storage/file_store.py`
- `evaluation/chat.py`

关键点：

- 固定 `session_id` 连续 3 轮真实 Milvus/OpenAI chat 已验证。
- session snapshot 会随 `evaluation/chat.py` run 写出 `session.json`，包含 messages、summary、tool traces。
- session summary 已升级为结构化 JSON schema：`zhishu.session_summary.v1`。
- `chat_in_space()` 会传 bounded history，不再把全量历史直接交给 agent。
- 资料型追问会把上一轮用户问题作为短上下文进入 retrieval query。
- chat citation snippet 使用较完整 chunk text，避免答案数字无法从返回 citations 复查。

最新真实 chat baseline：

- `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`

已知风险：

- summary 是规则式结构化抽取，只是过渡实现；后续应参考 `../nanobot` 的 LLM session compaction/topic memory，把 summary 更新改为 LLM 结构化总结。
- citation 选择是启发式 rerank，未做真实 cross-encoder reranker 或 LLM judge。
- 多 kb / 多 source 的真实 chat baseline 还没有单独跑。

## memory

状态：无真实实现。

下一步：等 chat session 稳定后，再设计 `space` 语义下的 memory；不要复活旧 topic memory。

## report

状态：无真实实现。

下一步：后续只做 citation-backed report，不做自由总结式报告。

## frontend

状态：代码存在，build 未验证。

风险：

- 依赖未安装时 `npm --workspace apps/web run build` 会失败：`tsc: not found`。
- 前端只支持 markdown/web 导入，未实现 PDF 上传。

## evaluation / test

当前推荐 focused baseline：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. pytest tests/test_retrieval_preview.py tests/test_space_chat_api.py tests/test_controlled_agent_loop.py tests/test_sources_api.py tests/test_file_store_space_kb.py tests/test_backend_cleanup.py tests/test_indexing.py tests/test_milvus_adapter.py -q
```

最新结果：

```text
52 passed in 1.01s
```

真实 RAG baseline：

- ingest: `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503`
- Milvus retrieval: `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`
- Chat session: `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`
