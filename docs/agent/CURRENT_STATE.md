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

## 当前代码布局

- 仓库 phase 1 已收口为 `frontend/ + backend/` 双根目录。
- 前端真实工程根目录是 `frontend/`。
- 后端真实工程根目录是 `backend/`，Python 包位于 `backend/src/zhishu/`。
- FastAPI 唯一真实入口是 `backend/src/zhishu/api/main.py`。
- 根目录 `package.json` 和 `scripts/dev_api.py` 只保留轻代理职责。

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

当前前端代码状态：

- `frontend` 已重构为 `Chat-first` 工作台：默认先进入大聊天界面，而不是“先导入资料”的 demo 骨架。
- 前端主调用契约已开始收口到 `workspace` BFF；workspace overview、chat stream、session detail、retrieve preview、upload-pdf、source chunks、assets 都已有 `/api/workspaces/...` 路由承接。
- `App.tsx` 已从大而全页面组件收缩为薄编排层；主状态与聊天流式逻辑分别下沉到 `useWorkspaceState()` 和 `useWorkspaceChat()`。
- 默认支持无 `space` 的 direct chat，前端走新 `POST /api/chat/stream`。
- 选中 `space` 后，聊天输入栏左侧可直接上传 PDF；前端只暴露 PDF 入口，默认带出文件名标题并走 `paper` parser。
- `资料库` 已独立成单独页面，用于查看当前 source 列表和 `Retrieval Preview`。
- `Retrieval Preview` 不再只看文本块；`table/image` 类 media chunk 已可进入检索预览结果。
- MinerU 本地 service 返回的 `images` 资产现已在 PDF ingest 时落盘到对应 `source/assets/` 目录，并可通过 API 按 `source_id + asset_ref` 访问。
- `space` 内 grounded chat 现走 `POST /api/spaces/{space_id}/chat/stream`，会话恢复仍使用 `/spaces/{space_id}/chat/sessions` 和 detail 接口。
- 会话状态仍按 `space_id` 隔离存放在浏览器 `localStorage`。
- 消息区已接入轻量 markdown 渲染，支持段落、列表、行内代码、粗斜体和 fenced code block。
- 聊天页样式已进一步压平：顶部从大卡片改为轻 topbar，左侧和资料列表降低卡片堆叠感，聊天气泡随内容宽度自然伸缩。
- 资料页分块预览现会区分文本块、表格块、媒体块；表格优先使用 MinerU `table_html/table_body` 渲染，图片/图表块先显示结构化说明卡。
- 资料页媒体块现已支持真实图片预览：前端通过 `/api/sources/{source_id}/assets/{asset_ref}` 拉取位图，而不是只展示 `asset_refs` 文字。
- grounded chat 的 citations 现在也会按文本/表格/图片类型展开显示。
- citations 默认折叠，不再一上来挤占聊天区。
- citation 区域已从气泡式卡片收敛成更弱化的注释区，不再做“点击后跳转资料页”的联动。
- assistant message 的 `citations` 已持久化到 message metadata；切页或恢复 session 后，依据不会丢失。

保留的旧代表性 artifacts：

- `.artifacts/runs/paper-pdf-mineru-hybrid-20260430c`
- `.artifacts/runs/tcm-pdf-book-mineru-hybrid-20260430b`
- `.artifacts/runs/x02-pdf-mineru-hybrid-20260430b`
- `.artifacts/runs/mineru-default-selection-20260430a`
- `.artifacts/runs/mineru-service-smoke-20260430a`

## Fresh 验证

Focused tests:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=backend/src:. pytest tests/test_retrieval_preview.py tests/test_space_chat_api.py tests/test_controlled_agent_loop.py tests/test_sources_api.py tests/test_file_store_space_kb.py tests/test_backend_cleanup.py tests/test_indexing.py tests/test_milvus_adapter.py tests/test_session_summary.py -q
```

结果：

```text
52 passed in 1.01s
```

Milvus retrieval:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=backend/src:. python evaluation/retrieve.py --manifest .artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json --mode milvus --name schema-kb-public-milvus-retrieve-20260503 --query "What problem does DFlash solve?" --query "How does DFlash use diffusion models for drafting?" --query "How much speedup does DFlash achieve compared with EAGLE-3?"
```

结果：

```text
运行目录: .artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503
mode: milvus
public query JSON contains_topic_id=False
```

Chat session:

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=backend/src:. python evaluation/chat.py --manifest .artifacts/runs/20260503-025046-schema-mineru-paper-20260503/manifest.json --mode milvus --llm openai --session-id eval_chat_session_engineered2_20260503 --name chat-session-engineered2-20260503 --query "What problem does DFlash solve?" --query "How does it use diffusion models for drafting?" --query "That method you just described: what speedup does it report compared with EAGLE-3?"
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

Local live demo smoke:

```text
services:
- MinerU local service: http://127.0.0.1:8001
- Zhishu API: http://127.0.0.1:8000
- Web dev server: http://127.0.0.1:5173

real pdf:
- testing/pdfs/2602.06036_paper.pdf
- parser: paper

results:
- upload-pdf -> 201
- source status -> ready
- chunks -> 32
- chat session list/detail -> ok
- grounded chat with citations -> ok
```

## 未验证

- 没有跑全量 pytest。
- 没有做多 kb / 多 source 的真实 Milvus baseline。
- 还没有做浏览器点击级别的手动 UI smoke。
- 本轮没有固定新的真实前端 baseline artifact；当前只完成了代码重构、README 更新、前端 build 和 targeted regression，没有新增人工点击验证证据。
- 当前环境下，部分 `pytest + TestClient` 的 API 用例可能卡住；本轮 workspace BFF 主要用前端 build、前端 targeted tests 和 route-load 作为 fresh 证据。
- grounded chat citations 目前复用了资料页的 media asset 能力，但还没有进一步做“聊天区内局部展开大图 / lightbox / 多图轮播”。
- 针对“知识库里有什么内容”这一类 corpus-level 问题，后端还没有 source-level catalog / overview tool，当前回答可能不完整。

## 下一步优先级

1. 聚焦后端补齐 `space` 级资料概览能力，解决“知识库里有什么内容”这类问题不能只靠 chunk retrieval 回答的问题。
2. 设计并实现 `list_space_sources` / `describe_space_catalog` 一类 source-level tool，并接入 chat 路由决策。
3. 用真实多 source / 多 session 数据做后端 baseline，确认 session 隔离、source 区分和概览回答不会互相污染。
4. 后续再把 chat session summary 从规则式过渡实现升级为 LLM 结构化总结，可参考 `../nanobot` 的 session compaction/topic memory。
