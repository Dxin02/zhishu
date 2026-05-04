# Task Backlog

## Done: phase 1 repo layout split

本轮已完成：

- 真实前端工程从旧 `apps/web` 收口到 `frontend/`。
- 真实后端包从旧 `src/zhishu` 收口到 `backend/src/zhishu/`。
- FastAPI 唯一入口并回 `backend/src/zhishu/api/main.py`。
- 根目录 `package.json`、`scripts/dev_api.py`、`scripts/dev_web.mjs` 改为轻代理。
- 根目录 `pyproject.toml` 收口为仓库工具配置层，后端打包配置落到 `backend/pyproject.toml`。
- 删除旧 `apps/` 与旧 `src/` 根目录，避免用户再看到误导性后端壳目录。

验证：

- `npm --prefix frontend run build` -> passed
- `PYTHONPATH=backend/src:. pytest tests/test_api_launcher.py tests/test_sources_api.py::test_delete_source_and_space_routes tests/test_space_chat_api.py::test_delete_workspace_chat_session_route tests/test_milvus_adapter.py::test_milvus_adapter_delete_source_accepts_list_result tests/test_backend_cleanup.py -q` -> `15 passed in 0.93s`
- `PYTHONPATH=backend/src:. python - <<'PY' ... from zhishu.api.main import create_app ...` -> route count `38`

仍未完成：

- phase 2 的 `tests/ / evaluation/ / scripts/` 配套目录继续清洗
- 浏览器点击级别 smoke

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

## Done: 前后端最小演示界面收敛

本轮已完成：

- `frontend` 左侧栏收敛为 `Spaces + Sessions`
- 主区只保留 `资料导入 / 资料列表 / Grounded Chat`
- 去掉前端 `Retrieval Preview` 面板
- 去掉前端 `Delete Source` 入口
- 保留 session 恢复，并新增显式“新建会话”入口，便于测试多个 session 是否独立
- session 本地状态按 `space_id` 隔离，不再复用一个全局 `zhishu-session`

验证：

- focused pytest: `5 passed in 0.02s`
- 前端 build fresh 结果：失败，原因仍是 `tsc: not found`

仍未完成：

- 没有真实浏览器 smoke

## Done: 本地 live demo 跑通

本轮已完成：

- 安装前端依赖并跑通 `npm --prefix frontend run build`
- 启动本地 MinerU service (`127.0.0.1:8001`)
- 启动 Zhishu API (`127.0.0.1:8000`)
- 启动前端 dev server (`127.0.0.1:5173`)
- 后端新增最小 `upload-pdf` 入口，支持前端真实上传 PDF
- 用 `testing/pdfs/2602.06036_paper.pdf` + `paper` parser 跑通上传、MinerU 解析、自动索引、grounded chat、session 恢复

验证：

- `pytest tests/test_sources_api.py tests/test_backend_cleanup.py -q` -> `8 passed in 0.74s`
- `npm --prefix frontend run build` -> passed
- live smoke:
  - upload-pdf -> `201`
  - source status -> `ready`
  - chunks -> `32`
  - chat session list/detail -> ok

残余问题：

- 浏览器点击级别 UI smoke 还没做

## Done: 前端改为 Chat-first 工作台

本轮已完成：

- `frontend` 从“Create Space / 导入资料 / 资料列表 / Sessions / Grounded Chat` 的 demo 结构，重构为默认大聊天界面。
- 默认支持无 `space` 的 direct chat。
- 后端新增 `POST /api/chat/stream` 和 `POST /api/spaces/{space_id}/chat/stream`，前端统一改为流式渲染。
- PDF 上传入口移动到聊天输入栏左侧，只保留 PDF 路径；自动从文件名带出标题，默认走 `paper` parser。
- `资料库` 页面重新承载 source 列表和 `Retrieval Preview`，不再与聊天区混在一起。
- README 已按真实仓库入口和新交互更新。

验证：

- targeted pytest: `tests/test_space_chat_api.py::test_direct_chat_returns_answer_without_space tests/test_space_chat_api.py::test_direct_chat_stream_returns_sse_events`
- `npm --prefix frontend run test -- --run src/api/client.test.ts`
- `npm --prefix frontend run build`

残余风险：

- 没有做真实浏览器 smoke。
- 没有固定新的真实前端 artifact baseline。

## Next: 浏览器点击级别 smoke

背景：

前端交互已经从旧 demo 骨架大改为 `Chat-first` 工作台，但还没有真实浏览器确认交互是否顺手。

应该做：

- 启动真实后端，用浏览器实际走一遍 `无资料直聊 -> 创建 Space -> 输入栏上传 PDF -> 资料库查看状态/检索预览 -> 回到聊天页 grounded chat`。
- 验证多个 session 是否互不污染。
- 确认 direct chat、space chat、资料库切换时不会让用户迷路。

不做：

- 不新增 report/memory/planner。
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

- 修复 API 类型或调用不一致。

不做：

- 不重设计 UI。
- 不做后端新功能。

## Done: MinerU media asset serving

本轮已完成：

- MinerU parse payload 现在会显式返回 `assets`。
- PDF ingest 会把 media assets 落盘到对应 `source/assets/` 目录。
- API 新增 `GET /api/sources/{source_id}/assets/{asset_ref}`。
- 资料页媒体块已改为真实图片预览，不再只显示 `asset_refs` 文字。

验证：

- focused pytest: `5 passed in 0.72s`
- web tests: `12 passed`
- web build: passed

残余风险：

- 目前只在资料页 chunk 预览侧使用 asset API。
- grounded chat citations 还没有接图片/图表位图预览。

## Done: chat-side media preview

本轮已完成：

- grounded chat citations 不再只显示“X 条依据”。
- citation 现已按 `text/table/image` 分类型展开显示。
- 图片依据会直接显示 thumbnail。
- citation 所需 `metadata / text / page_no` 已在后端 payload 中保留。
- assistant message 的 citations 已持久化到 message metadata，session restore 后仍可显示。
- citations 默认折叠，且不再做跳转资料页联动。

验证：

- targeted pytest: `1 passed`
- web tests: `12 passed`
- web build: passed

残余风险：

- 聊天区还没有做 lightbox / 更大图查看。
- 还没有做真实浏览器 smoke 来确认聊天区内依据展开的最终观感。

## Done: workspace BFF and App split

本轮已完成：

- 后端新增 `/api/workspaces/...` 路由组，覆盖 workspace overview、chat stream、session detail、retrieve preview、upload-pdf、source chunks、assets。
- 前端 API client 已改走 `workspace` 主契约，主流程不再显式依赖 `default_kb` 或旧 source 路径拼接。
- `App.tsx` 已收口为薄编排层，状态与聊天流式逻辑拆到 `useWorkspaceState / useWorkspaceChat`。
- 页面组件已拆为 `WorkspaceSidebar / WorkspaceHeader / WorkspaceChatPane / WorkspaceLibraryPane`。

验证：

- `npm --prefix frontend run build` -> passed
- `npm --prefix frontend run test -- --run src/api/client.test.ts src/chat/renderMessage.test.ts` -> `15 passed`
- workspace route-load -> `total=8`

残余风险：

- 当前环境下，某些 `pytest + TestClient` 在 workspace API 场景仍可能卡住，本轮没有把这组回归全部 fresh 跑通。
- 主产品下一步仍应回到后端 `space` 级资料概览能力，而不是继续做前端结构拆分。

## Next: 后端补齐知识库概览能力

背景：

- 用户已经明确指出，问“知识库里有什么内容”时，当前回答不全面。
- 这是后端能力边界，不是前端展示问题。
- 当前 agent 主路径基本只有 `retrieve_knowledge`，偏向 chunk retrieval QA，不适合做 source-level catalog / corpus overview。

应该做：

- 新增 `list_space_sources` / `describe_space_catalog` 一类 tool 或等价后端能力。
- 输出至少要覆盖：
  - 当前 `space` 下有哪些 source
  - 每份 source 的标题、状态、来源类型
  - 可选的 source-level 摘要或主要章节
- 让 chat 在识别“资料库里有什么 / 这个空间有哪些资料 / 帮我概览一下知识库”这类问题时，优先走 catalog 能力，而不是只做 chunk retrieval。
- 准备真实多 source 数据验证概览回答，而不是继续用单论文 baseline 推断。

不做：

- 不重做 parser / RAG schema / report。
- 不把这个能力泛化成通用 planner 或多工具平台。

## Next: 多 source / 多 session 后端 baseline

背景：

- 前端会话和 space 交互已经基本可演示。
- 下一步真正的风险点在后端长期使用质量，而不是按钮布局。

应该做：

- 准备真实多 source `space` 数据。
- 固定多个 session，验证 session 间 summary、history、source scope 不互相污染。
- 重点验证以下问题：
  - “知识库里有什么内容”
  - “刚才另一个会话提到的论文这里有没有”
  - “这个 space 里哪几篇资料讨论了同一个主题”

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
