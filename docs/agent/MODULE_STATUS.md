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

状态：可继续支持 chat/session 开发。

关键点：

- 主路径是 Milvus hybrid。
- `auto` 可 fallback 到 lexical，但要求 Milvus 时不能静默降级。
- public retrieval 输出已确认不包含 `topic_id`。
- citation 选择仍是简单规则，未做质量调参。

风险：

- 泛问在当前 baseline 下仍可能优先命中实验段。
- citation filter 仍是字符串级兜底。

## chat / session

状态：代码存在，下一轮优先处理。

关键文件：

- `src/zhishu/api/routes/chat.py`
- `src/zhishu/application/chat/space_chat.py`
- `src/zhishu/application/agent/orchestrator.py`
- `src/zhishu/application/agent/tools.py`
- `src/zhishu/infrastructure/storage/file_store.py`
- `evaluation/chat.py`

已知风险：

- summary 是简单拼接，不是真正压缩记忆。
- 真实 LLM 多轮 chat 未在本轮验证。
- 下一轮应检查 session history、tool trace、citations 是否能稳定承接。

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
41 passed in 0.96s
```

真实 RAG baseline：

- ingest: `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503`
- Milvus retrieval: `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`
