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

保留的旧代表性 artifacts：

- `.artifacts/runs/paper-pdf-mineru-hybrid-20260430c`
- `.artifacts/runs/tcm-pdf-book-mineru-hybrid-20260430b`
- `.artifacts/runs/x02-pdf-mineru-hybrid-20260430b`
- `.artifacts/runs/mineru-default-selection-20260430a`
- `.artifacts/runs/mineru-service-smoke-20260430a`

## Fresh 验证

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
public query JSON contains_topic_id=False
```

## 未验证

- 没有跑全量 pytest。
- 没有重新跑真实 chat / 多轮 session。
- 没有做多 kb / 多 source 的真实 Milvus baseline。
- 前端 build 未验证；此前失败原因是 `node_modules` 缺失导致 `tsc` 不存在。

## 下一步优先级

1. 做稳 chat session 多轮上下文，用上述 Milvus baseline 作为资料检索基础。
2. 再处理 frontend build/API 对齐。
3. 后续再考虑 memory/report。

下一轮不要重新做 RAG 调参、parser/MinerU 优化或 chunk 策略调整，除非 chat 暴露具体证据问题。
