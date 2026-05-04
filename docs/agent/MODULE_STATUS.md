# Module Status

## ingest / parser

状态：可用 baseline 已固定。

关键点：

- Markdown/Web/PDF 导入代码存在。
- PDF baseline 走本地 MinerU service，已用真实论文 PDF 跑通。
- API 现已新增最小 `upload-pdf` 入口，允许前端上传 PDF 后直接走 MinerU 解析和自动索引。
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
- `retrieve-preview` 已放开 `table/image` media chunk，不再只返回文本 chunk。
- MinerU media asset 已新增 API 访问路径：`GET /api/sources/{source_id}/assets/{asset_ref}`。
- grounded chat citations 已能复用同一套 `text/table/image` 预览数据，且会随 session restore 一起恢复。

风险：

- 泛问在当前 baseline 下仍可能优先命中实验段。
- citation rerank 仍是启发式，不是学习排序模型。
- 主 chat 检索链路是否也应显式提升 media chunk 召回权重还未单独评估；本轮主要完成的是 `retrieve-preview + 资料页预览` 与 asset serving。
- 目前仍缺少 source-level catalog / corpus overview 能力；对“知识库里有什么内容”这类问题，普通 chunk retrieval 容易答不全。

## chat / session

状态：单 session 已完成工程化加固 baseline。

关键文件：

- `backend/src/zhishu/api/routes/chat.py`
- `backend/src/zhishu/application/chat/space_chat.py`
- `backend/src/zhishu/application/agent/orchestrator.py`
- `backend/src/zhishu/application/agent/tools.py`
- `backend/src/zhishu/infrastructure/storage/file_store.py`
- `evaluation/chat.py`

关键点：

- 固定 `session_id` 连续 3 轮真实 Milvus/OpenAI chat 已验证。
- session snapshot 会随 `evaluation/chat.py` run 写出 `session.json`，包含 messages、summary、tool traces。
- session summary 已升级为结构化 JSON schema：`zhishu.session_summary.v1`。
- `chat_in_space()` 会传 bounded history，不再把全量历史直接交给 agent。
- 资料型追问会把上一轮用户问题作为短上下文进入 retrieval query。
- chat citation snippet 使用较完整 chunk text，避免答案数字无法从返回 citations 复查。
- assistant message 会把 citations 写入 message metadata，前端恢复历史 session 时仍能显示依据。

最新真实 chat baseline：

- `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`

已知风险：

- summary 是规则式结构化抽取，只是过渡实现；后续应参考 `../nanobot` 的 LLM session compaction/topic memory，把 summary 更新改为 LLM 结构化总结。
- citation 选择是启发式 rerank，未做真实 cross-encoder reranker 或 LLM judge。
- 多 kb / 多 source 的真实 chat baseline 还没有单独跑。
- 当前 agent 主工具仍基本只有 `retrieve_knowledge`；没有显式的资料目录概览工具，所以多资料场景下的 corpus-level 问题还不稳。

## memory

状态：无真实实现。

下一步：等 chat session 稳定后，再设计 `space` 语义下的 memory；不要复活旧 topic memory。

## report

状态：无真实实现。

下一步：后续只做 citation-backed report，不做自由总结式报告。

## frontend

状态：已切到 `Chat-first` 交互，且前端主编排已拆出 `workspace` BFF + hooks；build 已通过，真实浏览器 smoke 仍未完成。

关键点：

- 仓库 phase 1 目录已收口为 `frontend/ + backend/`；前端真实工程根目录现为 `frontend/`。

- 默认首页已改为大聊天界面，支持无 `space` 的 direct chat。
- 后端已新增 `POST /api/chat/stream`，前端 direct chat 和 grounded chat 都改为流式渲染。
- 前端主入口 `App.tsx` 已收口，新的主要边界是 `WorkspaceSidebar / WorkspaceHeader / WorkspaceChatPane / WorkspaceLibraryPane` 和 `useWorkspaceState / useWorkspaceChat`。
- `workspace` API 现已覆盖前端主流程：workspace overview、workspace chat stream、workspace session detail、workspace retrieve preview、workspace upload-pdf、workspace source chunks、workspace assets。
- `space` 模式下，PDF 上传入口移动到聊天输入栏左侧；只暴露 PDF 路径，默认文件名带出标题并走 `paper` parser。
- `资料库` 重新成为独立页面，包含 source 列表和 `Retrieval Preview`。
- session 仍支持历史恢复和显式“新会话”，浏览器状态继续按 `space_id` 隔离存储。
- 聊天消息已接入轻量 markdown 渲染，当前覆盖段落、列表、粗斜体、行内代码和 fenced code block。
- UI 已从重卡片风格收敛到更扁平的 pane/topbar 布局，侧栏拥挤感和顶部存在感已下降。
- 资料页检索结果和 chunk 预览已按 `text/table/image` 分类型展示；表格块优先用 `table_html/table_body` 渲染，不再只显示成长条文本。
- 资料页媒体块现已能显示真实图片预览，前端通过 source asset API 拉取图片。
- grounded chat citations 已开始复用同一套 media 预览能力。
- citations 默认折叠，展示形态已弱化为正文下方的注释区。
- citation 点击跳资料页的交互已移除，避免聊天区和资料区混成一套强联动 UI。

风险：

- 还没有做浏览器点击级别的手动 smoke。
- direct chat 是新的轻量入口，还没有做真实人工体验验证。
- 当前环境下，某些 `pytest + TestClient` 验证可能卡住；做 workspace API 结构重构时，需要优先采用 build、focused tests、route-load 或更轻量脚本补 fresh 证据。
- markdown 渲染目前是自定义轻量实现，不是完整 CommonMark；若后续出现表格、引用块、标题层级等需求，需要单独扩展或替换。
- grounded chat citations 已有基础 media 预览；若要进一步向 RAGFlow 靠近，下一步更像是做更强的大图查看和布局细节，而不是重新补 asset 能力。

## evaluation / test

当前推荐 focused baseline：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh && conda activate zhishu && PYTHONPATH=backend/src:. pytest tests/test_retrieval_preview.py tests/test_space_chat_api.py tests/test_controlled_agent_loop.py tests/test_sources_api.py tests/test_file_store_space_kb.py tests/test_backend_cleanup.py tests/test_indexing.py tests/test_milvus_adapter.py -q
```

最新结果：

```text
52 passed in 1.01s
```

真实 RAG baseline：

- ingest: `.artifacts/runs/20260503-025046-schema-mineru-paper-20260503`
- Milvus retrieval: `.artifacts/runs/20260503-031426-schema-kb-public-milvus-retrieve-20260503`
- Chat session: `.artifacts/runs/20260503-144841-chat-session-engineered2-20260503`
