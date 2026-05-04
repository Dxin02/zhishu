# Architecture

## 当前真实结构

```text
backend/src/zhishu/api/main.py                  FastAPI 入口
frontend/                         Vite + React 前端
backend/src/zhishu/api/                   routes / schemas / dependencies
backend/src/zhishu/domain/                dataclass models
backend/src/zhishu/application/ingestion/ import / normalize / chunk
backend/src/zhishu/application/retrieval/ indexing / retrieve-preview / rerank
backend/src/zhishu/application/chat/      space chat session
backend/src/zhishu/application/agent/     controlled agent loop + tools
backend/src/zhishu/infrastructure/        FileStore / MinerU / Milvus / LLM / embeddings
evaluation/                       真实资料验收脚本
tests/                            focused pytest
```

## 当前主线

当前项目主线是：

```text
space -> kb -> source -> chunk -> Milvus -> retrieve -> chat session
```

不是：

```text
topic -> ...
```

`topic_id` 现在只存在于低层兼容层：

- 读取旧 `chunks.jsonl`
- Milvus entity/schema/output field 兼容

新功能、新接口、新前端类型不要再把 `topic_id` 当主语义。

## 核心边界

### Source / Job

- `Source`: `source_id / kb_id / space_id / source_type / title / uri / status / tags / metadata`
- `IngestJob`: `job_id / source_id / kb_id / space_id / stage / parse info`

### FileStore

真实真相源路径：

```text
data/spaces/<space_id>/kbs/<kb_id>/sources/<source_id>/
  source.json
  document.md
  blocks.jsonl
  chunks.jsonl
```

### Chunk

当前主字段：

- `chunk_id`
- `source_id`
- `kb_id`
- `space_id`
- `text`
- `title`
- `section_path`
- `block_ids`
- `page_no`
- `tags`
- `citation_anchor`
- `available_int`
- `mom_id`
- `metadata`

兼容字段：

- `topic_id`

说明：

- chunk 生成路径已经按 `kb_id / space_id` 写入。
- public API 和 retrieval payload 不再输出 `topic_id`。

### Milvus

- collection 当前按 kb 拆分
- collection 名称：`zhishu_<kb_id>`
- entity/schema 包含：`chunk_id / source_id / kb_id / space_id / topic_id / ...`
- `topic_id` 仅保留为兼容字段，不是主作用域字段

### Retrieval

- 主检索策略：Milvus hybrid
- `preview_space_retrieval()` 先 resolve `space -> kb_ids`
- 再逐 kb 调 `preview_kb_retrieval()`
- public hits / filters / debug payload 使用 `kb_id / space_id`

## 主要调用链

### ingest

```text
POST /api/kbs/{kb_id}/sources/import
-> import_source()
-> markdown/web/pdf normalize
-> build_chunks()
-> FileStore.write_document_artifacts()
-> FileStore.save_chunks()
-> optional index_source_chunks()
```

### index

```text
index_source_chunks()
-> FileStore.get_chunks()
-> embedding_provider.embed_documents()
-> chunk_to_milvus_entity()
-> vector_store.upsert_chunks(kb_id=...)
```

### retrieve

```text
POST /api/spaces/{space_id}/retrieve-preview
-> preview_space_retrieval()
-> resolve kb_ids under space
-> preview_kb_retrieval() per kb
-> Milvus dense / sparse / hybrid
-> rerank_candidates()
-> public payload with kb_id / space_id
```

### chat

```text
POST /api/spaces/{space_id}/chat
-> chat_in_space()
-> restore or create ChatSession
-> ControlledAgentLoop.run_space_turn()
-> retrieve_knowledge tool if needed
-> save messages / summary / tool traces
```

## 当前已固定 baseline

真实 ingest baseline：

- `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503`

真实 Milvus retrieval baseline：

- `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`

当前基线含义：

- public retrieval JSON 不再暴露 `topic_id`
- top hits 保留 `kb_id / space_id`
- schema 已足够支持下一轮 chat/session 开发

## 当前不做

- 不做 parser/MinerU 优化
- 不做 chunk 策略调整
- 不做 RAG 调参
- 不做 memory/report 设计

这些都不是当前架构事实的一部分。
