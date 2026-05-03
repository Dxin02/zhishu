# Current State

## 当前主线

- 项目主线是 `space -> kb -> source -> chunk -> Milvus -> retrieve -> chat session`。
- `topic` 不是当前业务主线；公开 API、前端类型、retrieval payload 已不再暴露 `topic_id`。
- 低层仍保留少量 `topic_id` 兼容代码，只用于读取旧 chunk payload 和写/读历史 Milvus 字段；新功能不要依赖它。
- PDF parser 可走本地 MinerU service 或 cloud API；当前 baseline 使用本地 MinerU service。
- RAG 主检索策略是 Milvus hybrid；lexical 只作 smoke/fallback，不作为质量 baseline。

## 已稳定

- `Source / IngestJob / Chunk` 主字段使用 `space_id + kb_id + source_id + chunk_id`。
- FileStore 会把 source、blocks、chunks 落在 `data/spaces/<space_id>/kbs/<kb_id>/sources/<source_id>/`。
- `ChunkResponse`、前端 `Chunk/RetrieveHit`、retrieve-preview 输出使用 `kb_id / space_id`，不展示 `topic_id`。
- Milvus collection 当前按 kb 拆分，collection 名称形如 `zhishu_<kb_id>`。
- Milvus entity/schema 包含 `kb_id / space_id`；`topic_id` 只保留为兼容字段。
- `preview_space_retrieval()` 先解析 space 下可用 `kb_ids`，再逐 kb 检索并合并结果。

## 当前 Baseline

真实 PDF ingest artifact：

- `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503`
- PDF: `testing/pdfs/2602.06036_paper.pdf`
- blocks: 167
- chunks: 45
- chunk 策略：正文 `zhishu-pdf-naive`，media `zhishu-pdf-media`
- schema 检查：`kb_id / space_id` 无缺失、无不一致

最新 Milvus hybrid retrieval artifact：

- `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`
- mode: `milvus`
- collection: `zhishu_kb_005e8d9f0fd2`
- public output 检查：query JSON 不包含 `topic_id`，top hits 保留 `kb_id / space_id`
- 质量观察：drafting / speedup 问题命中可用；泛问 `What problem does DFlash solve?` 仍偏实验段，但不阻塞后续 chat/session 开发。

最新 chat session 工程化 artifact：

- `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`
- mode: `milvus`
- llm: `openai`
- session_id: `eval_chat_session_engineered2_20260503`
- 3 轮连续追问，session snapshot 固定 `messages=6 / tool_traces=3 / summary_schema=zhishu.session_summary.v1`
- 第三轮追问 retrieval query 只带 `Previous user question`，避免噪声 summary 污染检索。
- 第三轮命中 `chunk_src_67c889577f5b_015 / 5.1 Instruct Models`，答案中的 `2.4x / 2.2x` 可追溯到返回 citation snippet。

保留的旧代表性 artifacts：

- `.artifacts/runs/paper-pdf-mineru-hybrid-20260430c`
- `.artifacts/runs/tcm-pdf-book-mineru-hybrid-20260430b`
- `.artifacts/runs/x02-pdf-mineru-hybrid-20260430b`
- `.artifacts/runs/mineru-default-selection-20260430a`
- `.artifacts/runs/mineru-service-smoke-20260430a`

## Fresh 验证

Focused tests:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. pytest tests/test_retrieval_preview.py tests/test_space_chat_api.py tests/test_controlled_agent_loop.py tests/test_sources_api.py tests/test_file_store_space_kb.py tests/test_backend_cleanup.py tests/test_indexing.py tests/test_milvus_adapter.py tests/test_session_summary.py -q
```

结果：

```text
52 passed in 1.01s
```

Milvus retrieval:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. python evaluation/retrieve.py --manifest .artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json --mode milvus --name schema-kb-public-milvus-retrieve-20260503 --query "What problem does DFlash solve?" --query "How does DFlash use diffusion models for drafting?" --query "How much speedup does DFlash achieve compared with EAGLE-3?"
```

结果：

```text
运行目录: .artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503
mode: milvus
public query JSON contains_topic_id=False
```

Chat session:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=src:. python evaluation/chat.py --manifest .artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json --mode milvus --llm openai --session-id eval_chat_session_engineered2_20260503 --name chat-session-engineered2-20260503 --query "What problem does DFlash solve?" --query "How does it use diffusion models for drafting?" --query "That method you just described: what speedup does it report compared with EAGLE-3?"
```

结果：

```text
运行目录: .artifacts/runs/20260503-144841-chat-session-engineered2-20260503
messages=6
tool_traces=3
summary_schema=zhishu.session_summary.v1
turn3 grounded=True
turn3 citations include chunk_src_67c889577f5b_015
turn3 answer numbers appear in returned citation snippets
```

## 未验证

- 没有跑全量 pytest。
- 没有做多 kb / 多 source 的真实 Milvus baseline。
- 前端 build 未验证；此前失败原因是 `node_modules` 缺失导致 `tsc` 不存在。

## 下一步优先级

1. 按用户最新要求，下一轮先做前后端最小演示闭环：删减前端无用功能，只保留基础展示。
2. 后续再把 chat session summary 从规则式过渡实现升级为 LLM 结构化总结，可参考 `../nanobot` 的 session compaction/topic memory。
3. 后续再做真实 reranker/citation selection 和多 kb / 多 source chat baseline。
