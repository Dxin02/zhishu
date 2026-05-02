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
资料上传 -> 自动入库 -> 检索预览 -> 证据化长过程问答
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

创建 `.env` 文件：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=your_openai_compatible_base_url
EMBEDDING_MODEL=your_embedding_model
LLM_MODEL=your_llm_model

MINERU_BACKEND=local
MINERU_API_KEY=optional_if_using_cloud_api

MILVUS_URI=./data/milvus_lite.db
```

具体变量名以 `.env.example` 为准。

### 3. 启动后端

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

---

## 仓库说明

```text
zhishu/
├── backend/        # FastAPI 后端
├── frontend/       # Vite + React 前端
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