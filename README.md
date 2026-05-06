<p align="center">
  <img src="./docs/assets/zhishu-logo.jpg" alt="知枢 Zhishu logo" width="360" />
</p>

# 知枢 Zhishu

知枢是一个面向资料学习场景的本地知识库与证据化问答系统。

它提供从资料上传、解析、切块、索引，到检索问答与引用回溯的完整闭环。当前交互以 `Chat-first Workspace` 为主：默认先进入聊天界面，创建 `Space` 后即可上传 PDF 并在该空间内进行 grounded chat。

## 功能

- 支持 `PDF`、`Markdown`、`Web` 资料导入
- 支持自动完成 `parse -> chunk -> embed -> index`
- 支持 `Space` 作用域下的资料管理与检索
- 支持 grounded chat 与 citation 回溯
- 支持资料库页面查看已导入资料、分块与检索预览
- 支持本地 `MinerU` 解析服务
- 默认使用 `Milvus Lite`
- 支持多模态 embedding、LLM query enhancement 和 LLM judge rerank

## 技术栈

- Backend: `FastAPI`
- Frontend: `Vite + React`
- Parser: `MinerU`
- Vector Store: `Milvus Lite`（默认） / `Milvus Standalone`（可选）
- Embedding / LLM: `OpenAI` 兼容接口 + 本地多模态 embedding

## 目录

```text
zhishu/
├── frontend/          # Web 前端
├── backend/           # Python 后端
├── models/            # 可选：本地多模态 embedding 模型目录
├── docker-compose.yml # 可选：外部 Milvus Standalone
└── README.md
```

## 两种运行方式

### 1. 最小可运行

适合先确认系统能启动、上传资料、完成 grounded chat。

- 向量库：`Milvus Lite`
- embedding：`OpenAI` 兼容文本 embedding
- parser：本地 `MinerU` service

这条路径依赖最少，但不是当前项目的多模态最佳 baseline。

### 2. 当前推荐 baseline

适合复现当前项目已经验证过的主链。

- 向量库：`Milvus Lite`
- embedding：本地 `Qwen3-VL-Embedding-2B`
- query enhancement：`auto -> llm`
- rerank：`auto -> llm_judge`
- parser：本地 `MinerU` service

如果你要复现当前仓库里已经固定的多模态 RAG 效果，优先按这条路径走。

## 环境要求

- Python `3.11+`
- Node.js `20+`
- 一个可用的 `OpenAI` 兼容模型接口
- 本地可访问的 `MinerU` 服务

推荐额外环境（复现当前 baseline 时）：

- 可用 `CUDA` GPU
- 本地 `Qwen3-VL-Embedding-2B` 模型目录
- `transformers >= 4.57.0`
- `torch`
- `qwen-vl-utils`

## 1. 安装

### 后端

```bash
python -m pip install -e "./backend[retrieval,dev]"
```

如果你要复现当前多模态 embedding baseline，再额外安装：

```bash
python -m pip install "transformers>=4.57.0" "qwen-vl-utils>=0.0.14" "torch"
```

说明：

- `backend[retrieval]` 会安装 `pymilvus` 和 `sentence-transformers`
- `Qwen3-VL-Embedding-2B` 额外依赖 `transformers/torch/qwen-vl-utils`
- 默认后端入口是 `backend/src/zhishu/api/main.py`

### 前端

```bash
npm install --prefix frontend
```

## 2. 配置环境变量

复制示例配置：

```bash
cp .env.example .env
```

### 最小可运行配置

`.env` 至少配置：

```env
ZHISHU_ENV=development
ZHISHU_WORKSPACE=.zhishu
ZHISHU_API_HOST=127.0.0.1
ZHISHU_API_PORT=8000
ZHISHU_CORS_ORIGINS=["http://127.0.0.1:5173","http://localhost:5173","http://127.0.0.1:4173","http://localhost:4173"]

ZHISHU_PDF_PARSER_BACKEND=mineru_local_service
ZHISHU_MINERU_LOCAL_SERVICE_URL=http://127.0.0.1:8001
ZHISHU_MINERU_LOCAL_BACKEND=hybrid-auto-engine

ZHISHU_VECTORSTORE=milvus
ZHISHU_MILVUS_URI=.zhishu/milvus_lite.db

OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=your_openai_compatible_base_url
ZHISHU_LLM_PROVIDER=openai
ZHISHU_LLM_MODEL=gpt-4o-mini

ZHISHU_EMBEDDING_PROVIDER=openai
ZHISHU_EMBEDDING_MODEL=text-embedding-3-small
```

### 两条 embedding 路线

当前默认路线：多模态 `Qwen3-VL-Embedding-2B`

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=your_openai_compatible_base_url
ZHISHU_LLM_PROVIDER=openai
ZHISHU_LLM_MODEL=your_chat_model

ZHISHU_EMBEDDING_PROVIDER=qwen3_vl_embedding
ZHISHU_QWEN3_VL_MODEL_NAME=/absolute/path/to/Qwen3-VL-Embedding-2B
ZHISHU_QWEN3_VL_DEVICE=cuda
ZHISHU_QWEN3_VL_QUERY_PROMPT=Retrieve relevant visual evidence for the query.
ZHISHU_QWEN3_VL_BATCH_SIZE=2

ZHISHU_QUERY_ENHANCER=auto
ZHISHU_RERANKER=auto
```

说明：

- 这条路线是当前项目唯一默认 baseline。
- 如果本地缺少 `Qwen3-VL-Embedding-2B` 模型目录，后端会直接报错并提示先下载，不再静默回退到 text-only。

如果你要显式切到文本路线，再手动改成：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=your_openai_compatible_base_url
ZHISHU_LLM_PROVIDER=openai
ZHISHU_LLM_MODEL=your_chat_model

ZHISHU_EMBEDDING_PROVIDER=openai
ZHISHU_EMBEDDING_MODEL=text-embedding-3-small

ZHISHU_QUERY_ENHANCER=auto
ZHISHU_RERANKER=auto
```

- 这条路线只使用文本 embedding。
- 不建议和已有多模态向量索引混用在同一个 RAG 项目里。

## 3. 启动 MinerU

知枢默认不内置 MinerU。你需要先在宿主机安装并启动 MinerU parse 服务。

示例启动命令：

```bash
mineru-api --host 127.0.0.1 --port 8001
```

服务健康检查：

```bash
curl http://127.0.0.1:8001/health
```

如果你没有本地 MinerU，也可以把 `.env` 切换到云解析路径：

```env
ZHISHU_PDF_PARSER_BACKEND=mineru_cloud_api
ZHISHU_MINERU_API_BASE_URL=https://mineru.net
ZHISHU_MINERU_API_TOKEN=your_token
```

## 4. 启动后端

```bash
PYTHONPATH=backend/src python -m uvicorn zhishu.api.main:app --host 127.0.0.1 --port 8000
```

后端默认地址：

```text
http://127.0.0.1:8000
```

健康检查：

```bash
curl http://127.0.0.1:8000/api/health
```

`/api/health` 会同时返回当前 embedding 路线是否在运行时可用：

- `embedding_available`
- `embedding_configured_device`
- `embedding_detail`

如果你配置了 `ZHISHU_QWEN3_VL_DEVICE=cuda`，但当前机器的 `torch.cuda.is_available()` 为 `false`，后端会直接报错，不再静默落到 CPU。

## 5. 启动前端

```bash
npm --prefix frontend run dev
```

前端默认地址：

```text
http://127.0.0.1:5173
```

## 6. 使用流程

1. 打开前端首页
2. 直接开始无资料聊天，或在左侧创建 `Space`
3. 进入某个 `Space` 后，在输入栏旁上传 PDF
4. 系统自动完成解析、切块、embedding 和索引
5. 在聊天页进行 grounded chat
6. 在资料库页查看已导入资料、检索预览和分块内容

说明：

- 前端默认连接 `127.0.0.1:8000`
- `Space` 是聊天和资料检索的作用域
- `KB` 是 `Space` 内部的知识库单元
- 上传 PDF 后默认会自动导入并创建索引，见后端导入链路

## 可选：外部 Milvus Standalone

默认 quickstart 不需要 Docker，也不需要外部 Milvus 集群，`Milvus Lite` 会直接使用本地文件库：

```env
ZHISHU_MILVUS_URI=.zhishu/milvus_lite.db
```

如果你希望切到外部 Milvus Standalone，可使用根目录 `docker-compose.yml`：

```bash
docker compose up -d
```

然后把 `.env` 改成：

```env
ZHISHU_MILVUS_URI=http://127.0.0.1:19530
```

说明：

- 这个 `docker-compose.yml` 只负责启动外部 Milvus 依赖
- 它不启动 backend、frontend、MinerU
- 它不是默认 quickstart 路径

## 当前推荐的复现结论

如果你只想确认项目能跑通：

- 使用 `OpenAI` 文本 embedding
- 使用 `Milvus Lite`
- 使用本地 `MinerU`

如果你想复现当前仓库已经验证过的多模态效果：

- 使用本地 `Qwen3-VL-Embedding-2B`
- 启用 `auto` query enhancement / rerank
- 使用真实 PDF 资料做检索与 grounded chat 验证

## License

TBD
