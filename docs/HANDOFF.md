# HANDOFF

当前主线只有一条：继续把 `RAG` 往 `RAGFlow` 细节层面追平。

## 已固定基线

- raw baseline: `.artifacts/runs/x02-raw-ragflow-http-stage1-demo/`
- previous rerun: `.artifacts/runs/x02-zhishu-ragflow-migrated-20260429a/`
- current rerun: `.artifacts/runs/x02-zhishu-ragflow-media-20260430b/`
- parser: `RAGFlow DeepDOC`
- embedding: `text-embedding-v4`
- vector store: local `Milvus Lite`
- chunk count:
  - raw `10`
  - previous rerun `10`
  - current rerun `10`

固定查询：

1. `如何正确认识和把握主观能动性和客观规律性的关系`
   - raw top1 id: `c0a084c85c47f9e6`
   - previous rerun top1 id: `chunk_src_fa780a089c36_001`
   - current rerun top1 id: `chunk_src_ca7c63950b6b_003`
2. `认识世界和改造世界的关系是什么`
   - previous rerun top1: `chunk_src_fa780a089c36_003`
   - current rerun top1: `chunk_src_ca7c63950b6b_003`
   - raw HTTP baseline 暂无第二条固定 retrieval 文件

## 这轮新增

- import 已支持 `parser_id: naive | book | paper`
- DeepDOC worker 已改回默认 `Pdf()` 粗文本主链，同时把 mixed media 拆成独立 `table/figure`
- chunking 已支持 `text` 主链 + 独立 `table/image` chunks
- 真实多模态样本：`.artifacts/runs/tcm-pdf-media-20260430b/`
- 真实 `paper` 样本：`.artifacts/runs/paper-pdf-media-20260430b/`

## 下一会话建议

1. 继续比对 `book / paper` 与参考实现的 section merge 细节
2. 追 `x02` retrieval top1 仍未回到旧 rerun 的原因
3. 再决定 `table/figure` 是否进入首轮融合检索，不动前端

## 约束

- 遇到环境、模型、parser、后端选择问题，先问用户
- 不允许静默降级
- 测试和验证只认真实数据，不认 mock milestone
