# 知枢

知枢是一个以资料解析、建库、检索为核心的本地知识处理项目。当前主线工作是把 RAG 主干做扎实，再继续推进 chat 和 memory。

## 现在能做什么

- 解析真实 PDF，当前使用本地 `RAGFlow DeepDOC` 作为 parser
- 本地完成 chunk、parent-child materialization、embedding、Milvus 检索
- 运行 `retrieve-preview`，查看 dense / sparse / fused / parent-child 调试结果
- 保留真实运行产物，便于和固定 baseline 做回归比较

当前已经用真实 PDF 跑通并固定了一条 RAG baseline：

- parser: `RAGFlow DeepDOC`
- embedding: DashScope compatible `text-embedding-v4`
- store: local Milvus Lite
- fixed case: `.artifacts/runs/x02-ragflow-parity-20260429h/`

## 当前重点

- 主攻 `RAG`
- `chat` 暂缓扩展
- `memory` 暂缓扩展

具体目标和进度看：

- [docs/CURRENT.md](/home/wdx/Project/zhishu/docs/CURRENT.md)
- [docs/rag.md](/home/wdx/Project/zhishu/docs/rag.md)
- [docs/HANDOFF.md](/home/wdx/Project/zhishu/docs/HANDOFF.md)
- [AGENTS.md](/home/wdx/Project/zhishu/AGENTS.md)

## 开发环境

默认使用用户指定环境：

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python
```

如果环境、模型、parser、检索后端需要变更，必须先和用户确认，不能静默降级。

## 常用命令

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest -q
/home/wdx/miniconda3/envs/zhishu/bin/python -m ruff check src tests apps
/home/wdx/miniconda3/envs/zhishu/bin/python -m uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
```
