# Handoff

## 本轮目标

完成 RAG / Milvus / storage schema 主线收口，固定可继续开发的 Milvus baseline，并减少 `topic_id` 对后续会话的干扰。

## 当前结论

- 当前业务主线是 `space -> kb -> source -> chunk -> Milvus -> retrieve -> chat session`。
- public API、前端类型、retrieve-preview 输出不再暴露 `topic_id`。
- `topic_id` 只保留在低层兼容代码中：旧 chunk payload 回读、Milvus entity/schema/output field 兼容。
- RAG 主检索 baseline 是 Milvus hybrid，不是 lexical。
- 本轮不做 parser/MinerU、chunk 策略、RAG 调参、chat/memory/report/frontend。

## 本轮代码修改

- `src/zhishu/application/retrieval/indexing.py`
  - VectorStore 协议和调用改为 `kb_id`。
- `src/zhishu/infrastructure/vectorstore/milvus.py`
  - Adapter 主方法改为 `kb_id`。
  - 新增 `collection_name_for_kb()`。
  - `collection_name_for_topic()` 只作为兼容 alias。
  - schema/entity/filter 明确包含 `kb_id / space_id`。
- `src/zhishu/application/retrieval/preview.py`
  - `preview_topic_retrieval` 改为 `preview_kb_retrieval`。
  - public hits、filters、debug payload 去除 `topic_id`。
- `src/zhishu/api/schemas.py`
  - `ChunkResponse` 去除 `topic_id`。
- `src/zhishu/api/routes/sources.py`
  - chunk API response 过滤 `topic_id`。
- `apps/web/src/api/types.ts`
  - `Chunk` / `RetrieveHit` 改用 `kb_id / space_id`。
- chunk 生成路径不再显式传 `topic_id`，只传 `kb_id / space_id`。
- tests 增加 public retrieval payload 不含 `topic_id` 的回归保护。

## 最新验证

Focused tests:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. pytest tests/test_retrieval_preview.py tests/test_space_chat_api.py tests/test_controlled_agent_loop.py tests/test_sources_api.py tests/test_file_store_space_kb.py tests/test_backend_cleanup.py tests/test_indexing.py tests/test_milvus_adapter.py -q
```

结果：

```text
41 passed in 0.96s
```

Milvus retrieval:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. python evaluation/retrieve.py --manifest .artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json --mode milvus --name schema-kb-public-milvus-retrieve-20260503 --query "What problem does DFlash solve?" --query "How does DFlash use diffusion models for drafting?" --query "How much speedup does DFlash achieve compared with EAGLE-3?"
```

结果：

```text
运行目录: .artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503
mode: milvus
query JSON contains_topic_id=False
top hits include kb_id / space_id
```

## Baseline Artifacts

- Ingest: `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503`
- Milvus retrieval: `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`

## 未验证

- 未跑全量 pytest。
- 未跑真实 chat / 多轮 session。
- 未跑多 kb / 多 source 的真实 Milvus baseline。
- 前端 build 未验证；此前失败是 `node_modules` 缺失导致 `tsc` 找不到。

## 下一步建议

下一轮直接做 chat session 多轮上下文：

- 从 `docs/agent/CURRENT_STATE.md` 和本 handoff 读取 RAG baseline。
- 使用 `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json` 作为资料。
- 跑 `evaluation/chat.py`，固定一个 `session_id` 连续问 2-3 轮。
- 检查 messages、summary、tool traces、citations 是否完整并能承接上下文。

不要在下一轮重新做 RAG 调参、parser/MinerU 优化或 chunk 策略调整，除非 chat 验证暴露具体证据问题。

## 给下一个 session 的启动提示词

```text
你正在接手知枢项目的新 session。请使用 zhishu-dev skill，并遵守 karpathy-guidelines。

先读：
- docs/agent/AGENT_RULES.md
- docs/agent/CURRENT_STATE.md
- docs/agent/MODULE_STATUS.md
- docs/agent/TASK_BACKLOG.md
- docs/agent/HANDOFF.md

当前 RAG / Milvus / storage schema baseline 已固定。不要重新做 RAG 调参或 parser 优化。

本轮任务：做稳 chat session 多轮上下文。使用已固定的 Milvus baseline artifact，运行真实 evaluation/chat.py，检查 session history、summary、tool traces、citations 和多轮承接。
```
