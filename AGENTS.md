# Repository Guidelines

## Current Focus

- `zhishu` 是独立实现，不依赖 nanobot runtime
- 当前唯一主线是把 `RAG` 做稳，并继续向 `RAGFlow` 细节追平
- `chat` 和 `memory` 暂缓，不抢主线

## Source Of Truth

- 总体目标与进度：`docs/CURRENT.md`
- RAG 模块目标：`docs/rag.md`
- 当前交接：`docs/HANDOFF.md`
- 固定 baseline artifact：`.artifacts/runs/x02-ragflow-parity-20260429h/`

## Workflow

1. 先确认当前模块目标，再动代码
2. 如果存在参考实现，优先按参考一步到位，不先做弱化版
3. 如果遇到环境选择、模型选择、parser 选择、后端选择问题，必须先询问用户
4. 不允许因为方便而静默降级到较弱方案
5. 如果没有真实数据可验证，先向用户要数据，不用 mock milestone 代替
6. 完成功能模块或阶段性里程碑后，再更新文档并固定 baseline

## Validation Rules

- 测试和验证以真实数据为准，不以 mock、toy string、临时最小样例作为完成证据
- 小型单元测试可以保留，但它们只能做回归保护，不能证明质量
- 真实验证产物必须保留在 `.artifacts/runs/<case-name>/`
- RAG 验证至少保留：
  - `document.md`
  - `blocks.jsonl`
  - `chunks.jsonl`
  - retrieval 输出
  - manifest
- 新实现必须与固定 baseline 比较，再判断是否继续推进

## Current RAG Baseline

- case: `.artifacts/runs/x02-ragflow-parity-20260429h/`
- fixed counts:
  - `54 total`
  - `46 searchable children`
  - `8 parent pseudo-chunks`
- fixed query results:
  1. `如何正确认识和把握主观能动性和客观规律性的关系`
     - top1: `191bc4df818e29c2`
  2. `认识世界和改造世界的关系是什么`
     - top1: `chunk_src_0a31552a9ce5_015`

以后所有 RAG 变更，都先和这份 baseline 比。

## Documentation Rules

- `README.md` 只回答“这个项目能做什么”
- `docs/CURRENT.md` 只保留当前目标、当前状态、当前基线，直接重写，不追加长历史
- 模块文档只保留模块目标、当前状态、下一步
- `docs/HANDOFF.md` 保持简短，只为下一次会话服务
- 不再维护大而散的设计稿文档集合
