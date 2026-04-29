# CURRENT

这个文档是动态重写的当前目标与进度，不追加历史流水。

## 项目分块

### RAG

- 目标
  - 把 `zhishu` 的 RAG 后端继续向 `RAGFlow` 细节追平
  - 当前后端先稳定 `parser_id: naive|book|paper`
  - 多模态默认开启，但不能打散 `naive` 文本主链
- 当前状态
  - 后端 import 已支持 `parser_id: naive|book|paper`，默认 `naive`
  - PDF chunk dispatch 已切到显式 family；`book/paper` 不再靠自动判断
  - DeepDOC worker 已改回默认 `Pdf()` 粗文本路径，同时把 mixed media 拆成独立 `table/figure`
  - chunking 已改成 `text` 主链 + 独立 `table/image` chunks
  - `x02` 新 rerun：`.artifacts/runs/x02-zhishu-ragflow-media-20260430b/`
  - `x02` 已恢复到 `46 blocks / 10 text chunks`
  - `paper` 新 rerun：`.artifacts/runs/paper-pdf-media-20260430b/`
  - `paper` 当前统计：`590 blocks`，`29 text + 9 table + 9 image chunks`
  - `tcm` 新 rerun：`.artifacts/runs/tcm-pdf-media-20260430b/`
  - `tcm` 当前统计：`161 blocks`，`9 text + 3 image chunks`
- 下一步
  - 继续核对 `book/paper` 与参考实现的 section merge 细节
  - 评估 `x02` retrieval top1 仍与旧 rerun 不一致的原因
  - 再决定 `table/figure` 是否需要进入首轮融合检索
- 状态
  - `in progress`

### Chat

- 目标
  - 基于稳定 RAG 主干再接入对话编排
- 当前状态
  - 暂缓，不作为当前开发重点
- 下一步
  - 等 RAG 主干继续稳定后再恢复
- 状态
  - `paused`

### Memory

- 目标
  - 在 RAG 与 chat 稳定后再做 topic memory
- 当前状态
  - 暂缓，不作为当前开发重点
- 下一步
  - 等上游主干稳定后再恢复
- 状态
  - `paused`

## 当前基线

- raw baseline: `.artifacts/runs/x02-raw-ragflow-http-stage1-demo/`
- previous rerun: `.artifacts/runs/x02-zhishu-ragflow-migrated-20260429a/`
- current rerun: `.artifacts/runs/x02-zhishu-ragflow-media-20260430b/`
- 输入 PDF: `#2024冲刺系列#X02分析题押题仿真模板【十页纸】！.pdf`
- 固定统计：
  - raw: `10 total`
  - previous rerun: `10 total`
  - current rerun: `10 total`

固定查询结果：

1. `如何正确认识和把握主观能动性和客观规律性的关系`
   - raw top1 id: `c0a084c85c47f9e6`
   - previous rerun top1 id: `chunk_src_fa780a089c36_001`
   - current rerun top1 id: `chunk_src_ca7c63950b6b_003`
2. `认识世界和改造世界的关系是什么`
   - previous rerun top1 id: `chunk_src_fa780a089c36_003`
   - current rerun top1 id: `chunk_src_ca7c63950b6b_003`
   - raw HTTP baseline 尚未固定第二条 retrieval 文件

## 文档维护规则

- 这个文件只保留当前目标、当前状态、当前基线
- 进入新阶段时直接重写，不追加长历史
- 模块细节写到对应模块文档里
