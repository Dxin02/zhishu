# 知枢 Zhishu

知枢是一个面向个人资料学习场景的本地知识库与证据化问答系统。

它支持用户上传 PDF、Markdown、网页等资料，自动完成解析、切分、向量化和索引构建，并在指定知识库范围内进行基于证据的问答。

知枢当前阶段的重点是完成稳定的资料入库和 RAG 闭环；后续会在此基础上借鉴 nanobot 等项目中的 session 管理、上下文规划和受控 AgentLoop 设计，逐步演进为资料型 Agent 系统。

---

## 项目定位

知枢不是通用聊天机器人，也不是简单的“上传文件后问答”Demo。

它更关注资料学习场景中的几个核心问题：

- 资料如何被可靠解析、切分和入库
- 问答结果如何基于证据生成
- citation 如何追溯到原始资料
- 多轮资料学习任务如何管理上下文
- 后续 Agent 能力如何在受控边界内扩展

当前版本先保证知识库底座可用，后续再逐步加入 session、context planner、工具白名单和长期学习状态。

---

## 当前能力

目前已经支持：

- 上传 `PDF`、`Markdown`、`Web` 三类资料
- PDF 默认使用本地 `MinerU`
- 支持显式切换到云端 `MinerU API`
- 支持 `naive`、`book`、`paper` 三种 chunk 策略
- 自动完成：

```text
parse -> chunk -> embed -> index
```

- 用户不需要手动点击索引
- 支持在 `space` 下管理一个或多个 `kb`
- 支持基于 `space` 范围的检索预览
- 支持基于检索证据的聊天
- 支持前端 `Chat-first` 工作台：
  - 默认可直接进行无资料对话
  - 创建 `space` 后在聊天输入栏旁上传 PDF
  - PDF 默认走 `paper` parser，并自动解析、切块、索引
  - `资料库` 独立页面查看 source 状态与检索效果
- 保留 citation、block、page、parent-child chunk 等调试与溯源信息

---

## 核心流程

资料入库流程：

```text
Upload Source
-> Parse
-> Chunk
-> Embed
-> Index
```

问答流程：

```text
User Query
-> Retrieve Evidence
-> Build Context
-> LLM Answer
-> Return Citation
```

后续 Agent 流程：

```text
User Message
-> Load Session
-> Plan Context
-> Retrieve Evidence
-> Call Allowed Tools
-> Answer / Update Session
```

---

## 核心概念

### Space

`space` 是知识库作用域。用户可以在一个 space 下管理多个知识库，并在该范围内进行检索和聊天。

### KB

`kb` 是具体知识库单元，用于组织一组相关资料。

### Source

`source` 表示一份原始资料，例如 PDF、Markdown 文件或网页。

### Job

`job` 表示资料处理任务。上传资料后，系统会自动执行解析、切分、向量化和索引构建。

### Chunk

`chunk` 是进入检索系统的基本内容单元。系统会保留 chunk 与原始 block、page、source 的对应关系。

### Citation

`citation` 是回答中的证据来源信息，用于追溯回答依据。

### Session

`session` 是后续 Agent 化的核心对象，用于维护一次围绕资料展开的多轮学习上下文。

---

## 与 nanobot 的关系

知枢会借鉴 nanobot 中的部分 Agent 基础设施设计，包括：

- session 管理
- 上下文拼装
- 对话状态维护
- 工具白名单
- AgentLoop 控制流
- 长任务阶段状态记录

但知枢不会直接复刻 nanobot，也不会做成通用 Agent 框架。

知枢的 Agent 能力会始终围绕资料学习场景展开，服务于：

- 资料检索
- 证据问答
- 多轮学习上下文
- 专题精读
- 阶段总结
- 长期知识整理

---

## 技术栈

| 模块 | 技术 |
|---|---|
| 后端 | FastAPI |
| 前端 | Vite + React |
| 解析 | MinerU 本地服务 / MinerU API |
| 向量库 | Milvus Lite |
| Embedding | OpenAI 兼容接口 |
| LLM | OpenAI 兼容接口 |

---

## 当前产品边界

当前主页面聚焦：

```text
默认聊天 -> 创建 Space -> 上传 PDF -> 自动入库 -> 证据化问答 -> 资料库查看检索效果
```
---

## 后续方向

后续重点包括：

- session 管理
- context planner
- 对话历史压缩
- 工具白名单
- 受控 AgentLoop
- 专题资料精读
- 阶段报告生成
- 主题级长期记忆
- 更稳定的解析质量评估
- 更细粒度的 chunk 策略
- parent-child 检索优化
---

## 快速开始

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd zhishu
```

### 2. 配置环境变量

创建 `.env` 文件，推荐直接从 `.env.example` 复制后再填值：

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

说明：

- chat LLM 默认读取 `OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL`
- embedding 默认也可直接复用 `OPENAI_*`
- 如需 embedding 专用端点，可改填 `ZHISHU_EMBEDDING_API_KEY / ZHISHU_EMBEDDING_BASE_URL / ZHISHU_EMBEDDING_MODEL`
- 当前真实 PDF baseline 使用本地 `MinerU service`

### 3. 安装依赖

```bash
python -m pip install -e ".[dev,retrieval]"
npm install
```

### 4. 启动 MinerU 本地服务

`zhishu` conda 环境中已包含 `mineru-api` 可执行文件。注意后端要占用 `8000`，所以 MinerU 请显式跑在 `8001`：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh
conda activate zhishu
mineru-api --host 127.0.0.1 --port 8001
```

健康检查：

```bash
curl --noproxy '*' http://127.0.0.1:8001/health
```

### 5. 启动后端 API

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh
conda activate zhishu
PYTHONPATH=backend/src:. python scripts/dev_api.py
```

说明：

- 这个 launcher 会固定使用 `127.0.0.1:8000`
- 如果旧的 zhishu `uvicorn zhishu.api.main:app` 进程，或其残留的 `multiprocessing.spawn` 子进程还占着 `8000`，它会先自动清理再启动
- 如果 `8000` 被别的非 zhishu 服务占用，它会拒绝自动杀进程，并把占用信息打印出来

健康检查：

```bash
curl --noproxy '*' http://127.0.0.1:8000/api/health
```

### 6. 启动前端

```bash
npm run web:dev
```

说明：

- 这个 launcher 会固定使用 `http://127.0.0.1:5173`
- 如果旧的本仓库 Vite 进程还占着 `5173`，它会先自动清理再启动
- 不再自动跳到 `5174/5175/...`

### 7. 浏览器操作路径

推荐直接使用真实 PDF：

- 文件：`testing/pdfs/2602.06036_paper.pdf`
- parser：前端固定走 `paper`

浏览器里建议按下面顺序走：

1. 打开 `http://127.0.0.1:5173`
2. 默认先进入大聊天界面，可直接做无资料对话
3. 在左侧创建 `Space`
4. 选中该 `Space` 后，在聊天输入栏左侧点击 `上传 PDF`
5. 前端会自动从文件名带出标题，确认后点 `导入并创建索引`
6. 导入完成后切到 `资料库` 页面，查看 source 状态和 `Retrieval Preview`
7. 回到聊天页，对当前 `Space` 做 grounded chat

### 8. 常见问题

`API 未连接`

- 先确认后端健康检查：`curl --noproxy '*' http://127.0.0.1:8000/api/health`
- 再确认前端固定跑在 `http://127.0.0.1:5173`
- 当前前端默认请求同机 `127.0.0.1:8000/api`；不要让 Vite 自动漂移到 `5174+`

`Port 8000 is occupied` / `Address already in use`

- 优先用 `PYTHONPATH=backend/src:. python scripts/dev_api.py`
- 这个脚本会自动清理当前仓库的旧 `uvicorn` 或 reload 残留进程
- 如果提示被非 zhishu 进程占用，说明真有别的服务占着 `8000`，需要先处理那个进程

`Port 5173 is already in use`

- 用 `npm run web:dev`
- 这个脚本会自动清理当前仓库残留的 Vite 进程组，并固定前端端口为 `5173`

`知识库里有什么内容` 回答不全

- 这是当前后端已知边界
- 目前主链路仍偏向 chunk retrieval 问答，不是 source-level 资料目录概览
- 下一步会补 `space` 级资料概览 / source catalog 能力，而不是继续靠普通检索硬答

---

## 仓库说明

```text
zhishu/
├── frontend/       # Vite + React 前端
├── backend/        # FastAPI + zhishu Python 包
├── docs/           # 本地开发说明、计划和阶段状态
├── .artifacts/     # 真实验证产物说明
├── README.md       # 项目说明
└── .env.example    # 环境变量示例
```

约定：

- `README.md` 只描述当前产品能力、定位和运行方式
- `docs/` 用于记录开发计划、技术方案和当前状态
- `.artifacts/` 只保留真实验证产物，不提交实验垃圾文件

---

## 开发原则

- 当前能力必须真实可运行
- 不为了展示而堆功能
- 回答优先基于 evidence
- citation 必须可追溯
- 检索和上下文过程需要可调试
- Agent 能力必须受控扩展
- 项目边界围绕资料学习场景展开

---

## License

TBD
