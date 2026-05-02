# Roadmap

## 阶段 0: 仓库清理与目标收口

目标：在后续功能开发前清理旧 artifacts、固定当前 baseline、明确 RAG 暂不优先优化。

输入：现有 `.artifacts/runs/`、`docs/agent/`、项目 skill。

输出：只保留代表性 artifacts；项目上下文固定在 `docs/agent/`；本地 `.codex` skill 不进入提交；文档明确后续目标。

验收标准：`.artifacts/runs/` 只保留当前 baseline；后续 roadmap 不再默认以 RAG 优化起手。

## 阶段 1: RAG 数据库 / schema 稳定性

目标：把当前 RAG 数据库、Milvus adapter、FileStore metadata 和 kb/space 边界检查到可继续开发的稳定状态。

输入：当前 `FileStore`、Milvus schema/filter、chunk metadata、保留的 baseline artifacts。

输出：明确的 schema 边界说明、必要的最小修正、fresh focused 验证结果、更新后的 baseline 说明。

验收标准：source/chunk/index/retrieval 的 metadata 字段一致；collection/filter 不混淆 space/kb；不再让 `topic_id` 遗留误导新开发；验证命令和 artifacts 记录完整。

## 阶段 2: chat session 与上下文管理

目标：把当前 `space chat` 从单轮可用提升到多轮可接力。

输入：已验证 retrieval 的真实资料 baseline；固定 `session_id` 的多轮问题。

输出：chat turns、session.json、messages、tool traces、summary。

验收标准：第二轮能读取 history/summary；资料型问题会检索；承接类问题可不检索；无证据不伪造 citation。

## 阶段 3: frontend 交互闭环

目标：前端完整覆盖当前后端主链。

输入：当前 API、真实后端环境。

输出：可用页面流程和构建产物。

验收标准：创建 space、导入资料、检索预览、聊天、查看 citation 都可在浏览器完成；build 通过。

## 阶段 4: memory 机制

目标：设计并实现 `space` 语义下的长期资料学习记忆。

输入：稳定 chat session 数据；明确 memory 需求。

输出：memory domain/use case/API/FileStore artifacts。

验收标准：memory 与 session summary 边界清楚；更新来源可追溯；用真实多轮学习数据验证。

## 阶段 5: report 生成

目标：基于已验证 chunks/citations 生成阶段性资料报告。

输入：sources、chunks、citations、可选 session summary。

输出：report artifact/API response，包含 citations。

验收标准：报告每个核心结论能追溯 evidence；不凭 LLM 生成无来源总结。

## 阶段 6: evaluation 体系

目标：把真实验证流程固定成可复用 baseline，并控制 artifacts 数量。

输入：保留的 baseline artifacts、后续功能验证 artifacts。

输出：标准 run 目录规范、case manifests、focused test allowlist、artifact 保留规则。

验收标准：新 session 能按文档复跑；每个 baseline 有命令、输入、输出、人工判断；过时 artifacts 不长期堆积。

## 阶段 7: AgentLoop 工具编排

目标：在保持受控边界的前提下扩展 agent 工具，而不是做通用平台。

输入：稳定 chat/retrieval/memory/report。

输出：受控工具白名单、调用策略、trace schema。

验收标准：每个工具有明确输入输出和验证；不允许无限 loop；trace 可回放。

## 暂缓阶段: parser / ingest 质量评测

目标：确认当前 Markdown、Web、PDF ingest 在真实资料上仍可运行，并固定 artifacts。

输入：真实 Markdown、HTML snapshot、PDF 文件；当前 `.env` / MinerU 配置。

输出：`.artifacts/runs/<case>/manifest.json`、`document.md`、`blocks.jsonl`、`chunks.jsonl`、`inspect.log`。

验收标准：fresh ingest 命令成功；人工检查 blocks/chunks；失败原因明确记录。

说明：当前 ingest 已有可用 baseline。除非后续功能暴露具体问题，或需要替换 baseline，否则不作为近期优先任务。

## 暂缓阶段: chunk / index 结构稳定性

目标：确认 chunk 结构满足 retrieval/citation，不混入明显噪声，并能完成 embedding/Milvus upsert。

输入：阶段 1 manifest；可用 embedding 与 Milvus 配置。

输出：indexed source、Milvus collection、chunk structure audit。

验收标准：source 到 READY；searchable chunks 均入库；chunk metadata 可追溯 source/block/page/section。

说明：当前 chunk/index 已够支撑后续功能开发。除非后续功能暴露具体问题，否则不主动优化。

## 暂缓阶段: retrieval / citation 可解释性

目标：让 retrieve-preview 和 chat citations 能稳定返回可解释证据。

输入：已索引真实资料；一组真实问题。

输出：query JSON、hit ranking、citation audit。

验收标准：top hits 与问题相关；citation 可回到原文；fallback 不静默；噪声引用记录到 backlog。

说明：当前 retrieval/citation 已够支撑后续功能开发。不要在没有具体问题时继续堆 RAG 调参。
