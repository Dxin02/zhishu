# 知枢

知枢是一个围绕用户资料构建本地知识库并进行证据化问答的后端项目。当前主线是把 `PDF / Markdown / Web -> 解析 -> chunk -> embedding -> Milvus -> grounded chat` 这条链路做稳，并把系统根模型收敛到 `space -> kb -> source/job/session`。

## 现在能做什么

- 上传 `pdf`、`markdown`、`web` 三类资料
- PDF 默认走本地 `MinerU`，也支持显式切到云端 `MinerU API`
- 按 `naive`、`book`、`paper` 三种策略切 chunk
- 自动完成 `parse -> chunk -> embed -> index`，用户不需要手动点索引
- 在 `space` 下管理一个或多个 `kb`
- 通过 `space` 作用域做检索预览和基于证据的聊天
- 保留 citation、block、page、parent-child chunk 等调试与溯源信息

## 当前产品边界

- 主页面目标是上传资料和聊天，不包含阶段总结、专题讨论、长期记忆等扩展功能
- 聊天只建立在检索证据之上，不依赖额外 summary 或 memory 旁路
- Agent 方向目前只保留最小可扩展骨架：`session`、上下文拼装、工具白名单

## 技术基线

- 后端：FastAPI
- 解析：MinerU 本地服务 / MinerU 云端 API
- 向量库：Milvus Lite
- Embedding / LLM：OpenAI 兼容接口
- 前端：Vite + React

## 仓库说明

- `README.md` 只描述产品当前能做什么
- `docs/` 用于本地开发说明、计划和当前状态，不作为产品说明维护
- `.artifacts/` 只保留真实验证产物说明，不提交实验垃圾产物
