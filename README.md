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
- 支持 `Milvus Lite` 向量检索

## 技术栈

- Backend: `FastAPI`
- Frontend: `Vite + React`
- Parser: `MinerU`
- Vector Store: `Milvus Lite`
- Embedding / LLM: `OpenAI` 兼容接口

## 目录

```text
zhishu/
├── frontend/   # Web 前端
├── backend/    # Python 后端
├── docker-compose.yml
└── README.md
```

## 环境要求

- Python `3.11+`
- Node.js `20+`
- 一个可用的 `OpenAI` 兼容模型接口
- 本地可访问的 `MinerU` 服务

## 环境变量

在仓库根目录创建 `.env`，至少配置下面这些项：

```env
ZHISHU_ENV=development
ZHISHU_WORKSPACE=.zhishu
ZHISHU_API_HOST=127.0.0.1
ZHISHU_API_PORT=8000
ZHISHU_CORS_ORIGINS=["http://127.0.0.1:5173","http://localhost:5173"]

ZHISHU_PDF_PARSER_BACKEND=mineru_local_service
ZHISHU_MINERU_LOCAL_SERVICE_URL=http://127.0.0.1:8001
ZHISHU_MINERU_LOCAL_BACKEND=hybrid-auto-engine

ZHISHU_VECTORSTORE=milvus
ZHISHU_MILVUS_URI=.zhishu/milvus_lite.db

ZHISHU_LLM_PROVIDER=openai
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=your_openai_compatible_base_url
OPENAI_MODEL=gpt-4o-mini

ZHISHU_EMBEDDING_PROVIDER=openai
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

## 安装

```bash
python -m pip install -e "./backend[retrieval]"
npm install --prefix frontend
```

## 启动

### 1. 启动 MinerU

```bash
mineru-api --host 127.0.0.1 --port 8001
```

### 2. 启动后端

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

### 3. 启动前端

```bash
npm --prefix frontend run dev
```

前端默认地址：

```text
http://127.0.0.1:5173
```

## 使用流程

1. 打开前端首页
2. 直接开始无资料聊天，或在左侧创建 `Space`
3. 进入某个 `Space` 后，在输入栏旁上传 PDF
4. 系统自动完成解析、切块和索引
5. 在聊天页进行 grounded chat
6. 在资料库页查看已导入资料、检索预览和分块内容

## 说明

- 前端默认连接 `127.0.0.1:8000`
- `Space` 是聊天和资料检索的作用域
- `KB` 是 `Space` 内部的知识库单元
- 上传 PDF 后默认会自动导入并创建索引

## License

TBD
