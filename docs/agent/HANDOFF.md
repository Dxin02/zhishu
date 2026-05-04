# Handoff

## 本轮目标

按已批准的 spec 执行仓库 phase 1 结构迁移，把真实工程根目录收口为 `frontend/ + backend/`，先解决用户拿到仓库后看不清前后端边界的问题。

## 本轮修改

- 真实前端工程从 `apps/web` 平移到 `frontend/`。
- 真实后端 Python 包从 `src/zhishu` 平移到 `backend/src/zhishu/`。
- 新增唯一 FastAPI 入口：`backend/src/zhishu/api/main.py`。
- `backend/src/zhishu/devtools/api_launcher.py` 改为使用 `zhishu.api.main:app`。
- 根目录 `scripts/dev_api.py` 改为后端代理，并自动补齐 `backend/src` 到 `sys.path` 和 `PYTHONPATH`。
- 根目录 `scripts/dev_web.mjs` 改为直接在 `frontend/` 下启动 Vite。
- 根目录 `package.json` 改成轻代理脚本，不再使用旧 workspace 指向。
- 新增 `backend/pyproject.toml` 作为后端打包配置；根目录 `pyproject.toml` 收口为仓库工具配置层。
- API tests 从 `from apps.api.main import create_app` 切到 `from zhishu.api.main import create_app`。
- `tests/test_backend_cleanup.py`、README 和 agent docs 已更新到新路径。
- 删除旧 `apps/` 和旧 `src/` 根目录。

## 修改文件

- `frontend/*`
- `backend/pyproject.toml`
- `backend/src/zhishu/api/main.py`
- `backend/src/zhishu/devtools/api_launcher.py`
- `package.json`
- `pyproject.toml`
- `scripts/dev_api.py`
- `scripts/dev_web.mjs`
- `README.md`
- `tests/test_api_launcher.py`
- `tests/test_backend_cleanup.py`
- `tests/test_jobs_api.py`
- `tests/test_sources_api.py`
- `tests/test_space_chat_api.py`
- `docs/agent/CURRENT_STATE.md`
- `docs/agent/MODULE_STATUS.md`
- `docs/agent/TASK_BACKLOG.md`
- `docs/agent/HANDOFF.md`

## 已验证

前端 build：

```bash
npm --prefix frontend run build
```

结果：

```text
built in 607ms
```

focused backend regressions：

```bash
PYTHONPATH=backend/src:. pytest tests/test_api_launcher.py tests/test_sources_api.py::test_delete_source_and_space_routes tests/test_space_chat_api.py::test_delete_workspace_chat_session_route tests/test_milvus_adapter.py::test_milvus_adapter_delete_source_accepts_list_result tests/test_backend_cleanup.py -q
```

结果：

```text
15 passed in 0.93s
```

route-load smoke：

```bash
PYTHONPATH=backend/src:. python - <<'PY'
from zhishu.api.main import create_app
app = create_app()
print(sum(1 for route in app.routes if '/api/' in getattr(route, 'path', '')))
PY
```

结果：

```text
38
```

## 未验证

- 未跑全量 pytest。
- 未跑真实浏览器点击级别 smoke。
- 未重新固定新的真实演示 artifact。

## 未解决问题

- phase 2 的目录清洗还没做：`tests/`、`evaluation/`、`scripts/` 仍在根目录。
- 当前 worktree 仍包含未提交的历史功能改动与本轮结构迁移改动混在一起，需要提交时小心挑选范围。
- 后端对“知识库里有什么内容”这类 source-level 目录问题依然没有本质解法。

## 影响范围

- 本轮只改仓库结构、启动入口、路径引用和文档。
- 不改变 parser / RAG / chat / session 的产品行为。

## 下一步建议

1. 先提交当前 phase 1 结构迁移。
2. 然后单开 phase 2，继续清洗 `tests/`、`evaluation/`、`scripts/` 目录边界。
3. 结构稳定后，再回到后端资料目录概览能力，而不是继续做零碎 UI 修补。

## 给下一个 session 的启动提示词

```text
你正在接手知枢项目的新 session。请使用 zhishu-dev skill，并遵守 karpathy-guidelines。

先读：
- docs/agent/AGENT_RULES.md
- docs/agent/CURRENT_STATE.md
- docs/agent/MODULE_STATUS.md
- docs/agent/TASK_BACKLOG.md
- docs/agent/HANDOFF.md

当前仓库 phase 1 目录迁移已完成：
- 前端真实工程根目录：frontend/
- 后端真实工程根目录：backend/
- FastAPI 入口：backend/src/zhishu/api/main.py
- 根目录 package.json 和 scripts 只是轻代理

下一轮不要重新碰 UI 细节。优先：
1. 评估是否提交当前 phase 1 worktree
2. 做 phase 2 的 tests/evaluation/scripts 目录清洗设计
3. 或回到后端 source-level catalog / corpus overview 能力
```
