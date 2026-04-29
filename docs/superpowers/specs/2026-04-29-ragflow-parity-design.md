# RAGFlow Parity Enrichment Design

## Goal

在 `zhishu` 中继续保留本地 `DeepDOC parse` 主线，但把 `chunking`、`retrieval`、`query processing`、`rerank`、`debug artifact` 尽快升级到更接近 `RAGFlow` 的行为层。目标不是增加新产品功能，而是把现有 RAG 主干做得更强、更稳、更可比对。

本轮允许直接调整现有 chunk 结构、检索调试输出和 artifact 字段，以结果优先，不为了兼容旧接口保留额外适配层。

## Scope

本轮只做 `RAG` 主线，且只做真正可能改善检索质量和可调试性的设计迁移：

- 迁移 `title-aware chunking`，包括 `group` / `hierarchy` 两类策略和回退路径
- 保留并增强 `token chunking`，补齐 `delimiter`、`children_delimiter`、上下文附着等细节
- 增加 `query analyze / rewrite / keyword expansion`
- 增加可选 `rerank` 阶段，并要求显式配置，不允许静默降级
- 扩充 retrieval debug 输出和真实 artifact
- 用真实 PDF case 与固定 baseline 比较，再决定继续推进

本轮不做：

- `chat`
- `memory`
- 与主线无关的 API/前端重构
- 为了“兼容旧字段”增加额外的长期双轨结构

## Constraints

- parser 继续使用本地 `RAGFlow DeepDOC`
- 当前唯一必须持续可比对的 baseline 是 `.artifacts/runs/x02-ragflow-parity-20260429h/`
- 遇到新模型选择属于明确的架构选择，允许引入，但必须显式配置；缺失配置时报错，不做静默回退
- 验证只认真实数据产物，不认 mock milestone

## Current Starting Point

当前 `zhishu` 已具备：

- `DeepDOC -> NormalizedDocument -> blocks -> chunks`
- `parent-child` materialization
- local sparse scoring
- Milvus dense / sparse / hybrid 调试入口
- baseline artifact 固化

当前主要短板：

- chunking 仍以线性 token flush 为主，标题信息几乎未参与结构化分块
- retrieval 仍缺少 query rewrite / keyword 扩展 / rerank 的完整链路
- debug 输出虽有骨架，但还不够贴近 `RAGFlow` 的分析视角
- parser 已保留 `layout_type`、`position_int` 等信息，但尚未被 chunker 充分利用

## Approach Options

### Option A: Patch Existing Naive Flow

只在现有 chunk builder 和 retrieval preview 上补几个细节。

优点：

- 改动最小
- 回归风险最小

缺点：

- 仍然离 `RAGFlow` 的结构性收益较远
- 后续还得返工到 title-aware chunking

### Option B: Rebuild Chunk/Retrieve Mainline On Current Block Stream

保留现有 parser 和文件真相源，但把 chunking、query processing、retrieval、rerank 主链升级成接近 `RAGFlow` 的结构。

优点：

- 收益最大且不需要重写 parser
- 与当前代码结构兼容度高
- 速度和效果最平衡

缺点：

- 改动会穿透 chunk schema、artifact 和测试

### Option C: Full Behavior Copy Of RAGFlow Layer

尽量把 `RAGFlow` 的行为组织整段搬进 `zhishu`。

优点：

- 最接近参考实现

缺点：

- 改动面最大
- 短期最容易打碎当前基线和仓库结构

## Recommended Approach

采用 `Option B`。

原因：

- `zhishu` 当前的 block 模型已经足够承载 `RAGFlow` chunker 的关键逻辑
- `section_path` 即使为空，也能从 `layout_type`、标题文本和行序中恢复足够的 title-aware grouping
- retrieval 已有 dense/sparse/hybrid 骨架，最短路径是增强候选链和 rerank，而不是推翻重做
- 这条路线可以最快产出更强结果，并保留对 baseline 的可比性

## Target Architecture

### 1. Parse Stage

保持不变：

- `RagflowDeepDocParser` 继续只负责 parse，不直接使用 `RAGFlow` 自带 chunking
- parser 输出继续保留：
  - `text`
  - `position_int`
  - `layout_type`
  - `tag`
  - `raw_box`

需要增强：

- 对明显的 `title/section/head` 类 block，补充更稳定的 heading 标记
- 为后续 chunker 提供连续行序和结构判断所需的轻量 metadata

### 2. Chunking Stage

引入策略化 chunking：

- `title_group_chunker`
- `title_hierarchy_chunker`
- `token_chunker`

默认 PDF 策略顺序：

1. 尝试 `title_hierarchy_chunker`
2. 标题层级信号不足时回退 `title_group_chunker`
3. 再回退 `token_chunker`

#### 2.1 Title-Aware Chunking

按 `RAGFlow` 的思想，把 block 流先转换成 line records，再做标题层级判断：

- 优先利用 block 自带 heading / layout 信息
- 不足时用标题正则和频率法估计层级
- 不混合多套层级规则，避免级别含义漂移

`group` 策略：

- 在相同 section 内持续合并
- 过小 chunk 允许吞并下一段
- 过大 chunk 强制截断

`hierarchy` 策略：

- 按标题树构造 chunk path
- 允许包含 heading content
- 在层级截断处生成更完整的语义上下文

#### 2.2 Token Chunking

`token_chunker` 负责兜底和补强：

- 支持 `delimiter_mode`
- 支持 `chunk_token_size`
- 支持 `overlapped_percent`
- 支持 `children_delimiters`
- 支持 `table_context_size`
- 支持 `image_context_size`

即使当前真实 case 主要是文本 PDF，也要把 media context 能力先接好，避免后面重构 chunk schema。

#### 2.3 Parent-Child Materialization

继续保留 parent-child 物化，但字段直接向 `RAGFlow` 靠拢：

- child：
  - `content_with_weight` 或等价文本字段
  - `content_ltks`
  - `content_sm_ltks`
  - `position_int`
  - `page_num_int`
  - `top_int`
  - `mom_id`
  - `mom_with_weight`
- parent：
  - `available_int = 0`
  - 保留完整 parent text 与定位信息

本轮允许直接重塑 `Chunk` dataclass 或转向更贴近检索实体的结构，而不是死守现有最小字段集。

### 3. Query Processing Stage

在 retrieval 前增加：

- query analyze
- query rewrite
- keyword expansion

输出至少包括：

- `original_query`
- `rewritten_query`
- `keywords`
- `analysis`

如果未配置相应模型：

- 不静默回退成旧逻辑
- 显式报配置缺失
- 允许通过配置关闭该阶段后再运行

这保证“弱化版 fallback”不会被误当成已追平实现。

### 4. Retrieval Stage

检索改造成多阶段候选构造：

1. dense recall
2. sparse recall
3. hybrid recall
4. local fusion normalization
5. threshold filtering
6. page-level candidate cutoff
7. parent-child expansion
8. rerank
9. final hit projection

#### 4.1 Sparse Side

保留 BM25 方向，但明确区分：

- 原始向量库 sparse 结果
- 本地可解释 BM25 候选
- 融合前后的排序变化

#### 4.2 Fusion

融合分数不再只依赖固定的本地粗权重。

本轮实现要求：

- 保留 dense/sparse 原始分数
- 统一到融合候选结构
- 融合逻辑单独封装，便于之后继续追平 `RAGFlow`

#### 4.3 Parent-Child Expansion

仍然在主候选截断之后展开 parent：

- 多个 child 命中时聚合成一个 parent
- parent 分数由 child 聚合而来
- debug 中保留 child 到 parent 的映射

#### 4.4 Rerank

在 parent-child expansion 之后接入 rerank：

- 输入为主候选文本
- 输出为最终 `reranked_hits`
- 保留 rerank 前后顺序变化

rerank 是本轮允许新增的模型调用链之一，按显式配置启用。

### 5. Artifact And Debug Stage

真实 artifact 需要扩充为可复盘结构。每次 run 至少保留：

- `document.md`
- `blocks.jsonl`
- `chunks.jsonl`
- retrieval outputs
- manifest

retrieval output 至少新增：

- `query_analysis`
- `rewritten_query`
- `keywords`
- `dense_raw_hits`
- `sparse_raw_hits`
- `hybrid_raw_hits`
- `fused_candidates`
- `filtered_candidates`
- `page_candidates`
- `parent_child_expansions`
- `rerank_inputs`
- `rerank_outputs`

manifest 需要记住：

- chunking strategy
- query processing config
- rerank config
- source case path
- baseline comparison summary

## Data Model Changes

允许直接调整以下结构：

- `Chunk`
- retrieval preview response payload
- artifact manifest schema

原则：

- 优先让字段表达接近真实检索实体
- 其次才考虑历史兼容
- 不维护长期双轨 schema

## Testing Strategy

测试分两层。

### Unit Regression

保留并新增最小单测，覆盖：

- title level resolution
- group chunker merge behavior
- hierarchy chunk path behavior
- token chunker children split
- parent-child materialization
- fusion logic
- rerank stage wiring

这些测试只做回归保护，不作为完成证据。

### Real Validation

真实验证必须基于固定 PDF case 输出新 artifact。

至少比较：

- total chunk count
- searchable child count
- parent pseudo-chunk count
- query 1 top1
- query 2 top1
- top-k 候选稳定性
- debug 输出完整度

如果引入新 query rewrite / rerank 后结果更优，但 chunk 统计变化明显，也允许继续推进；判断标准是 retrieval 结果和可解释性是否整体增强，而不是机械维持旧计数。

## Execution Order

按最短关键路径实施：

1. 重构 chunking 为策略化框架
2. 实现 `title_group_chunker` 与 `title_hierarchy_chunker`
3. 升级 `token_chunker` 与 parent-child schema
4. 升级 retrieval candidate pipeline
5. 接入 query analyze / rewrite / keyword expansion
6. 接入 rerank
7. 扩充 artifact 与 manifest
8. 跑真实 case，对比 baseline，固定新产物
9. 重写 `docs/CURRENT.md`、`docs/rag.md`、`docs/HANDOFF.md`

## Risks

### Risk 1: Title Signal In DeepDOC Output Is Unstable

处理方式：

- 优先使用 heading/layout 信号
- 不足时回退频率法
- 再不足时回退 token chunker

### Risk 2: New Query/Rerank Models Make Runs Non-Reproducible

处理方式：

- 把模型名和关键参数写入 manifest
- 保存 query rewrite 和 rerank 输入输出

### Risk 3: Chunk Schema Changes Break Existing Tests

处理方式：

- 先改单测，再改实现
- API 返回结构随新 schema 一起更新，不做长期兼容层

## Success Criteria

满足以下条件才能认为本轮完成：

- `zhishu` 已具备 title-aware chunking 与 token fallback
- retrieval 已具备 query processing、candidate fusion、parent-child expansion、rerank 主链
- 真实 case artifact 完整保留在 `.artifacts/runs/<case>/`
- 能与 `x02-ragflow-parity-20260429h` 做明确对比
- 文档被重写到新的当前状态

## Implementation Decision

本轮按 `Option B` 实施，直接以结果优先推进，不额外维护旧 schema 的兼容层。
