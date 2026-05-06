# Handoff

## 当前状态

- 当前系统主链已经固定为：
  - `Qwen3-VL-Embedding-2B`
  - `Milvus hybrid recall`
  - `LLM query enhancement`
  - `LLM judge rerank`
  - grounded chat
- workspace 已支持同一 `space` 下批量上传 PDF
- source 已支持文献级摘要元信息：
  - 新上传文献会在入库时抽取 `source_summary`
  - 旧文献会在读取 source 列表时自动回填摘要
  - 前端资料区已开始直接展示每篇文献的摘要概览
- `naive / book / paper` chunk 策略当前由用户显式选择
- 前端 `space / session / source` 已统一为编辑入口
- `/api/health` 已能暴露 embedding / query enhancer / reranker 的运行时状态
- embedding、direct chat / retrieval chat、MinerU env 这几类主要配置一致性问题已收口
- chat answer chain 已继续收口一轮：
  - `select_related_hits` 已从生产路径删除
  - grounded answer prompt 不再注入 `related_hits / 补充上下文`
  - Milvus retrieval 的 parent-child expansion 已前移到 rerank 之前
  - session context 已放宽为 `recent raw turns + compacted older turns + structured summary`
  - route 已改成 LLM 结构化判定，支持 `needs_retrieval / is_followup / standalone_query / intent_type`
  - retrieval query 当前优先使用 route 产出的 `standalone_query`，旧字符串路由仍兼容原 follow-up 拼接
  - citation 上限已放宽到 `8`，且会优先保留聚合后的 parent evidence block
  - grounded answer prompt 已从“短结论优先”改成“完整、信息密度高的回答优先”
  - `LLM judge reranker` 已支持 evidence roles：
    - 输出 `primary_evidence / contrast_evidence / supplemental_evidence / noise`
    - rerank 结果会写回 `judge_role`
    - `citation selection` 现已优先按 `judge_role` 选证据，启发式只保留兜底
- focused tests 当前 fresh 通过：
  - `backend/tests/test_rerankers.py`
  - `backend/tests/test_session_summary.py`
  - `backend/tests/test_controlled_agent_loop.py`
  - `backend/tests/test_retrieval_preview.py`
- 新建真实基线空间 `space_d525a1eb449d`，用 `paper` 策略完成了 `llm_agent` 目录下 10 篇论文的 parse/chunk/index：
  - 使用 `Qwen3-VL-Embedding-2B`
  - 第一阶段先 parse/chunk，第二阶段再串行 indexing
  - 10/10 source 当前都已 `ready`

## 当前关键问题

- 真实资料基线还没在这轮重构后完成 fresh 串行复跑：
  - 上一轮并发跑真实 preview/chat 时把系统顶爆过
  - 现在必须只做串行单轮验证，不能并发压 `Qwen3-VL`
- 证据包虽然已经变厚，但还没有完成真实质量确认：
  - OS-ATLAS / AndroidWorld 这类跨 source 问题是否仍有引用噪声，还需要 fresh 验证
- `LLM judge` 虽然已支持 evidence roles，但真实资料上能否稳定压掉 cross-source noise 还未 fresh 验证
- chat answer chain 还没有显式消费文献级 `source_summary`：
  - 现在资料库页面已经能展示“有哪些文献 / 每篇讲什么”
  - 但“概括资料库里有哪些论文、各自讲了什么”还没走专门的 source-overview answer path
- ingest job 状态与手动 indexing 结果还不完全一致：
  - source 已 `ready`，但部分 job stage 仍停在 `chunking/indexing`
  - 这不会阻塞检索/chat，但会污染调试语义

## 下一步计划

1. 先做真实单轮基线复跑，不做多轮 chat：
   - `What is OS-ATLAS and what problem does it solve?`
   - `How is OS-ATLAS different from AndroidWorld?`
   - `What does Agent S do?`
2. 每次只串行跑一个 query，检查：
   - rewritten / standalone query
   - `judge_role` 分布
   - citation source 分布
   - answer 是否明显更长、更完整
3. 如果真实结果仍有 cross-source 噪声，再继续收口 evidence set：
   - 优先调 `LLM judge` prompt / output schema
   - 少动或不再新增启发式语义规则
   - 先不扩到 memory/report
4. 把文献级 `source_summary` 接进 chat：
   - 优先支持“资料库里有哪些文献 / 每篇讲了什么 / 概括某篇文献”这类 overview 问答
   - 先走轻量 source-overview path，不要直接拉重检索链
5. 最后再收口 ingest job stage 回写问题

## 给下一个 session 的启动提示词

```text
你正在接手知枢项目的新 session。

先读：
- docs/agent/AGENT_RULES.md
- docs/agent/ARCHITECTURE.md
- docs/agent/TARGET.md
- docs/agent/HANDOFF.md

当前任务：
- 不再继续做零碎链路修补
- 直接用真实论文空间做单轮串行 baseline
- 验证这轮 chat answer chain 重构是否真的让回答更长、证据更多

当前真实资料空间：
- `space_d525a1eb449d`
- 资料目录：`downloads/papers_latest_topconf/llm_agent`
- embedding：`Qwen3-VL-Embedding-2B`

先确认：
- `select_related_hits` 已删除
- parent-child expansion 已前移
- session context 已变成 recent raw + compacted older + structured summary
- route 已支持结构化 `standalone_query`
- citation 上限已放宽到 8，且更偏向 parent evidence block
- `LLM judge` 已支持 `primary / contrast / supplemental / noise`
- 10 篇论文都已 `ready`
- 当前剩余问题是：真实基线未 fresh 复跑、citation 噪声未确认、job stage 回写未收口

本轮不做：
- 不改 embedding 主路线
- 不改 parser 选择策略
- 不并发跑真实 preview/chat
- 不扩 memory/report 主线

验证要求：
- 只做串行单轮验证
- 不要同时起多条重负载链路
```
