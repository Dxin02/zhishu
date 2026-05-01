# CURRENT

这个文档只保留当前主线、当前运行方式和当前验证边界，不追加历史流水。

## 当前目标

- 当前唯一主线：把 `space -> kb -> source/job/session` 这条闭环做稳
- 默认资料主入口：`PDF -> MinerU -> chunk -> embed -> Milvus -> grounded chat`
- 默认本地解析后端：`mineru_local_service + hybrid-auto-engine`
- 云端解析只作为显式切换：`mineru_cloud_api`

## 当前运行环境

- Conda 环境固定为 `zhishu`
- 本地执行前先运行：

```bash
source /home/wdx/miniconda3/etc/profile.d/conda.sh
conda activate zhishu
```

- 在当前仓库下直接跑 Python / pytest 时，统一带：

```bash
PYTHONPATH=src:.
```

- 常用验证命令：

```bash
PYTHONPATH=src:. pytest tests/test_space_kb_domain.py tests/test_file_store_space_kb.py tests/test_spaces_api.py tests/test_sources_api.py tests/test_pdf_auto_index.py tests/test_jobs_api.py tests/test_retrieval_space_api.py tests/test_controlled_agent_loop.py tests/test_space_chat_api.py -q
```

## 当前状态

- `space` 与 `kb` 已成为主根模型
- `source import` 已支持 `pdf / markdown / web`
- `pdf / markdown / web` 都能自动完成索引，不需要单独手动触发
- `jobs` 外部接口已切到 `space_id / kb_id`
- `retrieve-preview` 已切到 `space` 根，并支持按 `kb_ids` 聚合
- `space chat` 已接入最小闭环：
  - session 持久化
  - retrieval evidence 注入
  - agent context/tool seam
  - session summary 持久化
  - retrieval tool trace 落盘
  - session-first controlled agent turn
- `topic chat`、`memory`、`report` 相关旧文档与旧路由已从主链清理

## 当前基线

- 真实验证产物统一保留在当前 worktree 的 `.artifacts/runs/`
- `evaluation/ingest.py`、`evaluation/retrieve.py`、`evaluation/chat.py` 已按 `space/kb` 主线产出本地 run 目录
- 当前代码回归基线：
  - `space/kb` domain
  - file store reshape
  - spaces api
  - sources import
  - auto index
  - jobs api
  - space retrieval preview
  - controlled agent loop
  - space chat

## 文档维护规则

- 这个文件只保留当前目标、当前状态、当前基线
- 进入新阶段时直接重写，不追加长历史
- 运行环境变化必须同步写回这里
