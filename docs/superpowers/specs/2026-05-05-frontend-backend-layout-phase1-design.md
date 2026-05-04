# Frontend Backend Layout Phase 1 Design

## Goal

把当前仓库从“`apps/web` + `apps/api` 壳目录 + `src/zhishu` 真后端实现”这种混合结构，收口成用户一眼能看懂的双层目录：

- `frontend/`
- `backend/`

第一阶段只整理主路径和真实入口，不一次性搬动所有测试、评测和辅助脚本。

## Problem Statement

当前结构有三个明显问题：

1. `apps/web` 与 `apps/api` 在目录命名上看起来对称，但实际并不对称。
2. 后端真实实现全部在 `src/zhishu/*`，`apps/api/main.py` 只是启动壳，容易误导新接手者。
3. 根目录同时像前端工程根、后端工程根和协作根，用户拿到代码后不容易判断“哪里是前端、哪里是后端、哪里只是代理入口”。

这不是功能问题，而是交付结构问题。若不先收口目录边界，后续 README、启动脚本、测试路径和迁移说明都会持续显得别扭。

## Confirmed Scope

第一阶段只做主路径迁移和入口收口：

- `apps/web -> frontend/`
- `src/zhishu -> backend/src/zhishu`
- `apps/api/main.py` 的职责并回 `backend/src/zhishu/api/main.py`
- `pyproject.toml` 收口到 `backend/pyproject.toml`
- 根目录 `package.json`、`scripts/dev_api.py`、README 改成轻代理和说明层
- 修正前端 dev/build 路径
- 修正后端 dev 启动路径和 `uvicorn` module path
- 修正最小必要的测试导入与 `PYTHONPATH`

## Out of Scope

- 第一阶段不搬 `tests/`
- 第一阶段不搬 `evaluation/`
- 第一阶段不清洗 `.artifacts/`、`.zhishu/`、`output/`
- 不改 parser / RAG / session / frontend 产品行为
- 不做 phase 2 的“全仓配套目录重排”

## Target Layout

第一阶段完成后的目标结构：

```text
zhishu/
├─ frontend/
│  ├─ src/
│  ├─ package.json
│  └─ 其余前端构建文件
├─ backend/
│  ├─ pyproject.toml
│  ├─ src/zhishu/
│  │  ├─ api/
│  │  ├─ application/
│  │  ├─ core/
│  │  ├─ devtools/
│  │  ├─ domain/
│  │  └─ infrastructure/
│  └─ README.md (可选)
├─ docs/
├─ tests/
├─ evaluation/
├─ scripts/
├─ README.md
└─ package.json
```

目录语义应当非常直接：

- `frontend/` 是前端真实工程
- `backend/` 是后端真实工程
- 根目录是协作与总入口层，不再是假装自己也是前后端工程根

## Entry Point Design

### Backend

后端唯一真实入口改为：

```text
backend/src/zhishu/api/main.py
```

要求：

- FastAPI app 定义只保留这一份
- `uvicorn` 启动路径改成包内入口
- `scripts/dev_api.py` 只做根目录代理，不再依赖 `apps/api/main.py`

### Frontend

前端真实工程根改为：

```text
frontend/
```

要求：

- `frontend/package.json` 负责真实 dev/build/test
- 根目录 `package.json` 可保留轻代理脚本，方便继续使用：
  - `npm run web:dev`
  - `npm run web:build`
  - `npm run web:test`

## Compatibility Strategy

第一阶段不追求一步删除所有旧根级工具，而是追求：

1. 用户看到仓库时，主目录已经清楚
2. 你当前常用命令尽量还能继续用
3. 迁移风险集中在路径和入口，而不是业务逻辑

因此第一阶段允许存在轻代理：

- 根目录 `package.json` 代理到 `frontend/`
- 根目录 `scripts/dev_api.py` 代理到 `backend/`

但不再保留以下误导性结构：

- `apps/api`
- `apps/web` 作为真实前端目录

## Migration Sequence

### Step 1. Build New Roots

- 创建 `frontend/`
- 创建 `backend/`
- 平移前端真实工程到 `frontend/`
- 平移 Python 包到 `backend/src/zhishu`
- 把 Python 打包配置并到 `backend/pyproject.toml`

### Step 2. Collapse Backend Entry

- 删除 `apps/api` 的职责
- 在 `backend/src/zhishu/api/main.py` 放置唯一 app 入口
- 更新 `scripts/dev_api.py`
- 更新 `src/zhishu/devtools/api_launcher.py` 对工作目录与 module path 的假设

### Step 3. Collapse Frontend Entry

- 更新根 `package.json` 里的 workspace / `--workspace` / 路径脚本
- 让 `frontend/` 成为唯一真实前端工程
- 修正 dev/build/test 入口

### Step 4. Repair Imports and Paths

- 修正 `PYTHONPATH`
- 修正 `uvicorn` 模块路径
- 修正测试导入
- 修正 README 中的目录与启动说明

### Step 5. Fresh Verification

- 后端服务可启动
- 前端服务可启动
- 关键 focused tests 通过
- 前端 build 通过
- 健康检查和一条 workspace 主链路 smoke 正常

## Validation

第一阶段完成后，至少要有以下 fresh 证据：

### Backend

```bash
PYTHONPATH=backend/src:. python scripts/dev_api.py
```

以及：

```bash
curl http://127.0.0.1:8000/api/health
```

### Frontend

```bash
npm run web:dev
npm --prefix frontend run build
```

### Focused Regression

保留当前最关键的一组路径回归，例如：

- session / workspace 主链路
- source 上传 / 删除
- Milvus 适配器 focused regression

### Documentation

README 必须明确说明：

- `frontend/` 是前端工程
- `backend/` 是后端工程
- 根目录命令只是代理

## Risks

第一阶段最大风险不在业务逻辑，而在路径耦合：

- `PYTHONPATH=src:.` 的老假设
- `uvicorn apps.api.main:app` 的老启动方式
- `apps/web` workspace 路径
- 测试对根目录结构的隐式依赖
- 某些脚本对相对路径的假设

因此实施时要坚持：

- 不顺手改业务行为
- 不在迁移过程中夹带功能开发
- 一次只处理“目录/入口/脚本/文档”四类问题

## Success Criteria

第一阶段完成即满足：

1. 用户拿到仓库后，能一眼区分 `frontend/` 与 `backend/`
2. `apps/api` 不再作为误导性的后端壳目录存在
3. 当前演示主路径不坏
4. README 与真实结构一致
5. 第二阶段可在此基础上继续清洗 `tests/ / evaluation/ / scripts/`

## Phase 2 Preview

第二阶段再处理配套目录清洗，例如：

- `tests/` 是否拆为 `backend/tests/`
- `evaluation/` 是否并入 `backend/evaluation/`
- `scripts/` 是否区分 `frontend/` 与 `backend/`
- 根目录是否进一步瘦身

但这些不进入本轮实现。
