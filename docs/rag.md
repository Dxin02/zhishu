# RAG

## 目标

把 `zhishu` 的 RAG 主干做成稳定、可比较、可持续追平 `RAGFlow` 的实现。

## 当前实现

- parse:
  - 本地 `RAGFlow DeepDOC`
  - 默认保留 `heading / paragraph / table / figure`
  - 文本主链使用默认 `Pdf()` 粗粒度 sections，不再走 `separate_tables_figures=True`
- chunk:
  - PDF 入口委托到 `ragflow_chunking.py`
  - 用户显式选择 `parser_id: naive | book | paper`
  - `naive` 仍是默认主链
  - `naive` 现为 `text` 主链 + 独立 `table/image` chunks
- retrieval:
  - local lexical preview
  - Milvus dense
  - 本地 BM25 风格 sparse
  - `term_similarity * 0.7 + vector_similarity * 0.3`
  - threshold 过滤后做 page cutoff，再做 parent-child expansion
- debug:
  - 保留 `dense_raw / sparse_raw / hybrid_raw / dense_candidates / sparse_candidates / fused_candidates / filtered_candidates / page_candidates / parent_child_expansions`

## 当前固定 baseline

- raw case: `.artifacts/runs/x02-raw-ragflow-http-stage1-demo/`
- previous rerun: `.artifacts/runs/x02-zhishu-ragflow-migrated-20260429a/`
- current rerun: `.artifacts/runs/x02-zhishu-ragflow-media-20260430b/`

固定检查项：

- counts:
  - raw `10 total`
  - previous rerun `10 total`
  - current rerun `10 total`
- query 1:
  - raw top1 id: `c0a084c85c47f9e6`
  - previous rerun top1 id: `chunk_src_fa780a089c36_001`
  - current rerun top1 id: `chunk_src_ca7c63950b6b_003`

## 下一步

- 继续对照 `rag/app/book.py` 与 `rag/app/paper.py` 收紧 merge 细节
- 继续核对 `x02` retrieval top1 与旧 rerun 的差异
- 再评估 `table/figure` 是否要进入首轮融合检索

## 开发规则

- 有参考实现时，优先一步到位按参考做，不先做弱化版
- 没有明确参考时，先和用户讨论方案
- 真实验证必须保留到 `.artifacts/runs/<case-name>/`
