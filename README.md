# 知枢｜资料摄入、精读与长期记忆 Agent 系统

知枢是一个面向文档与网页资料的知识处理产品，覆盖资料摄入、结构化解析、知识库构建、检索、主题对话、长期记忆和阶段报告。它的目标不是单点问答，而是把“资料进入系统后如何被解析、理解、索引、追问、沉淀和复盘”这一整条链路做成可复用的 Agent 服务。



## 核心能力

- **资料摄入**：按 `topic -> source -> job` 组织资料，支持 `markdown`、`web`、`pdf` 三类入口。
- **文档解析**：PDF 默认走本地 `MinerU` 服务，可显式切换到云端 `MinerU API`；保留兼容 `RAGFlow DeepDOC` 的解析入口。
- **结构化分块**：保留 `block / chunk / page / citation` 元数据，支持 `naive / book / paper` 三种 PDF 分块模式。
- **知识库构建**：基于本地 `Milvus Lite` 建索引，支持 source/tag 过滤。
- **检索调试**：提供 `lexical / milvus / auto` 三种检索预览，保留 dense、sparse、融合、rerank、parent-child expansion 调试信息。
- **主题对话**：围绕 topic 执行多轮问答，支持证据引用和会话持久化。
- **长期记忆**：提供 topic 级 memory 读取与 refresh 入口，用于沉淀阅读历史、关键概念和未解决问题。
- **阶段报告**：支持按 topic 生成阶段性总结与报告。
- **可扩展验证链路**：产品主干保留业务能力，本地评测样本、实验脚本和运行产物默认留在工作台，不作为仓库内容提交。

## 当前实现状态

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| Topic / Source / Job API | 已实现 | FastAPI 提供 topic、source、job 基础管理接口。 |
| PDF 解析 | 已实现 | 默认 `mineru_local_service`，显式支持 `mineru_cloud_api`，兼容 `ragflow_deepdoc`。 |
| Markdown / Web 内容导入 | 已实现 | 已支持结构化写入与 chunk 落盘；网页正文规范化已接入。 |
| 自动网页抓取与动态渲染 | 部分实现 | 当前仓库以内容导入与规范化为主，完整抓取/render pipeline 仍待继续补齐。 |
| Chunk / Index / Retrieval | 已实现 | 包含 Milvus 索引、text-led 排序、解释型 query rerank。 |
| Topic Chat | 已实现 | 支持 topic chat、流式 chat、session 查询。 |
| Topic Memory | 已实现 | 支持 memory 读取与 refresh。 |
| Reports | 已实现 | 支持 topic 阶段报告读取与生成。 |
| Web Demo | 已实现 | `apps/web` 提供基础调试界面。 |
## 技术实现

- **后端**：FastAPI
- **核心模块**：`ingestion`、`retrieval`、`chat`、`memory`、`reports`、`agent`
- **向量存储**：Milvus Lite
- **Embedding / LLM**：默认 OpenAI 兼容接口
- **PDF 解析**：MinerU 本地服务 / MinerU 云端 API / RAGFlow DeepDOC 兼容入口
- **前端**：Vite + React

## 快速开始

### 1. 安装依赖

```bash
python -m pip install -e ".[dev,retrieval]"
npm install
```

### 2. 配置环境

```bash
cp .env.example .env
```

至少补齐以下配置：

```bash
OPENAI_API_KEY=your-key
ZHISHU_VECTORSTORE=milvus
ZHISHU_MILVUS_URI=.zhishu/milvus_lite.db
```

### 3. 启动 API

```bash
python -m uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
```

健康检查：

```bash
curl -sS http://127.0.0.1:8000/api/health
```

### 4. 启动前端调试界面

```bash
npm run web:dev
```

## MinerU 使用方式

知枢当前默认使用本地 `MinerU`：

```bash
ZHISHU_PDF_PARSER_BACKEND=mineru_local_service
ZHISHU_MINERU_LOCAL_SERVICE_URL=http://127.0.0.1:8001
ZHISHU_MINERU_LOCAL_BACKEND=hybrid-auto-engine
ZHISHU_MINERU_LOCAL_LANG_LIST=
```

### 本地模式

适合你已经在宿主机部署 `mineru-api` 的场景。常见启动方式：

```bash
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY \
  MINERU_MODEL_SOURCE=local \
  MINERU_DEVICE_MODE=cuda \
  mineru-api \
  --host 127.0.0.1 \
  --port 8001 \
  --enable-vlm-preload true
```

说明：

- 本地模式默认是知枢的首选路径。
- 默认把 `mineru-api` 放在 `127.0.0.1:8001`，避免和知枢自己的 `127.0.0.1:8000` API 端口冲突。
- 如果你在容器或沙箱内运行知枢，但 GPU 只在宿主机可见，应把 `mineru-api` 运行在宿主机，再让知枢通过 HTTP 调用。
- 如果你已经按自己的方式把 `mineru-api` 跑在别的地址，例如 `http://127.0.0.1:8000`，只需要覆盖 `ZHISHU_MINERU_LOCAL_SERVICE_URL`。
- 如果本地服务不可达，知枢会返回明确错误，提示你检查对应的 `.../health`，或者显式切到云端模式。

### 云端模式

如果当前机器没有部署本地 `MinerU`，可以显式切到云端：

```bash
ZHISHU_PDF_PARSER_BACKEND=mineru_cloud_api
ZHISHU_MINERU_API_BASE_URL=https://mineru.net
ZHISHU_MINERU_API_TOKEN=your-token
```

说明：

- 云端模式是**显式备用入口**，不是自动 fallback。
- 知枢不会在你以为自己正在使用本地 MinerU 时，静默切到云端。

## 常用命令

```bash
python -m ruff check src apps
```

## 项目结构

```text
apps/
  api/            FastAPI 入口
  web/            前端调试界面
src/zhishu/
  application/    资料摄入、检索、对话、记忆、报告、Agent 编排
  api/            API 路由与 schema
  core/           配置、错误、ID、时间等基础设施
  domain/         领域模型
  infrastructure/ MinerU、Milvus、LLM、Embedding、存储适配器
testing/pdfs/     真实验证样本
scripts/          运行所需脚本与适配器
```

## 后续安排

- 补齐更完整的网页抓取与动态渲染链路
- 继续增强 topic memory 的压缩与刷新策略
- 扩展跨文档精读、阶段总结和报告质量
- 完善评测体系与 A/B 验证链路

## 仓库说明

- `README.md` 是产品说明。
- `docs/`、`tests/`、`testing/`、`evaluation/`、运行日志、评测输出、工作区状态默认视为本地工作台资产，不作为仓库内容提交。
- 仓库主干只保留产品运行和交付所需的代码、配置与说明。
