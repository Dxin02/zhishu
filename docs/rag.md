# RAG 模块过程文档

## 文档目的

这不是一份理想化设计稿，而是当前 `zhishu` RAG 模块的阶段性过程文档，用来固定：

- 当前主线目标
- 已完成并验证过的实现
- 真实 PDF 上的验证结论
- 当前已知问题与边界
- 后续如果继续优化，应该从哪里接上

本文档用于 `main` 分支交接，不代表 `RAG` 已经最终完成。


## 当前主线

当前项目已经收口到下面这条主线：

- 以 `space -> kb -> source/job/session` 作为系统主结构
- 用户上传资料后自动完成 parse / chunk / embedding / index
- 当前优先保证真实 PDF 上的 RAG 质量
- 默认 PDF 解析路径是本地 `MinerU`
- 默认聊天检索路径是 `Milvus`

当前不作为主线继续推进的内容：

- `memory` 不是这一阶段的核心目标
- `topic/report/summary/theme discussion` 不是当前优先方向
- 不再保留任何围绕 `RAGFlow` 对齐的产品叙事


## 当前架构概览

### Ingestion

当前 PDF ingestion 主流程是：

1. 上传 PDF
2. 使用 `MinerU` 解析
3. 产出 `document.md`、`blocks.jsonl`
4. 基于结构做 chunk
5. 自动 embedding
6. 自动写入 `Milvus`
7. 资料进入可检索状态

用户主流程中不再保留手动索引步骤。

### Chunking

当前 chunking 不是单一路径，而是按 source/profile 选择策略：

- 非 PDF：`structured_text`
- PDF `book`：层级分块
- PDF `paper`：论文主节分块
- PDF 默认：`naive / linear`

当前 chunking 依赖的核心结构信号：

- `block_type`
- `layout_type`
- `section_path`
- `page_no`
- `position_int`

当前已做的通用结构处理包括：

- 过滤 `header / footer / page_number`
- 过滤明显的 `aside / sidenote / running header/footer`
- 媒体块与正文分流，不与正文混切
- 标题识别优先依赖 `heading`、`title/head layout`、结构化标题样式

### Retrieval

当前默认检索路径是 `Milvus`，不是 lexical fallback。

实际链路是：

1. query rewrite / query analysis
2. `Milvus dense recall`
3. 本地 `BM25` 风格 sparse 计算
4. dense + sparse 融合
5. rerank
6. parent-child expansion
7. citation selection
8. grounded answer

因此当前检索并不是“纯 dense 向量召回”，而是：

- `Milvus dense recall`
- 加上本地 sparse 信号
- 再经过一层重排和引用清洗

### Chat

当前 chat 已经接入大模型 API，并保留 grounded answer 约束：

- 默认检索模式走 `Milvus`
- LLM 与 embedding provider 已拆分配置
- 允许“基于证据的解释性补充”，不再死板限制只能复述原文
- tool trace、citation、session history 已能落盘


## 当前固定下来的有效工作

以下工作已经在 `refactor/space-kb-closure` 上完成并验证，属于需要保留的有效成果：

### 1. Space-KB-Session 主线闭环

- `space -> kb -> source/job/session` 结构已经基本成型
- session-first chat agent 已接入当前主链
- tool invocation、history persistence、grounded answer 能贯通

相关设计文档：

- [2026-05-01-space-kb-agent-closure-design.md](/home/wdx/Project/zhishu/docs/superpowers/specs/2026-05-01-space-kb-agent-closure-design.md)

### 2. 默认 chat retrieval 改为 Milvus

之前 chat 侧容易退回 lexical 路径，已经明确修正为：

- 默认请求 `Milvus`
- 缺少 embedding/vector store 时显式报错
- 不再静默退回更弱方案

对应提交：

- `c69e7f1 fix: default chat retrieval to milvus`

### 3. LLM 与 embedding provider 配置拆分

为支持：

- `LLM -> DPSK`
- `Embedding -> 百炼 / DashScope`

当前已支持独立 embedding 配置：

- `ZHISHU_EMBEDDING_API_KEY`
- `ZHISHU_EMBEDDING_BASE_URL`
- `ZHISHU_EMBEDDING_MODEL`

对应提交：

- `502cc78 fix: separate embedding provider endpoint config`

### 4. 聊天回答放宽为 grounded explanatory answer

当前 chat 不再只会机械摘抄检索片段，而是允许：

- 明确资料支持的直接结论
- 在引用证据基础上做有限解释性补充

这让资料不多时的回答质量明显好于之前的死板版本。

对应提交：

- `3bf66ac refactor: allow explanatory grounded answers`

### 5. 检索排序修正

之前存在一个真实问题：

- `rerank_candidates()` 已算出更合理的 `rerank_score`
- 但 space 级 merge 仍按旧 `score` 排序

这个 bug 已修正，space 级合并现在优先看 `rerank_score`。

对应提交：

- `6e58112 fix: tighten retrieval rerank ordering`

### 6. 最后一层引用噪声清洗

为避免明显不适合作为答案依据的 chunk 进入最终引用，当前增加了 citation 选择阶段的噪声过滤。

它主要压制：

- 安装/下载型块
- 明显代码块
- 不适合作为解释性问答证据的 setup snippet

对应提交：

- `4a1e110 fix: filter noisy chat citations`


## 当前 chunk / retrieval 方案判断

### 哪些部分是通用的

当前可以认为比较通用的部分是：

- 以 `MinerU block structure` 为中心的 chunk 输入
- 按 `book / paper / naive` 分策略
- 过滤 header/footer/page_number/aside 等布局噪声
- dense + sparse 融合召回
- parent-child expansion
- session 内 grounded chat 的主流程

这些都不是按某一份 PDF 文本硬编码出来的。

### 哪些部分仍然是启发式

当前仍然属于启发式、不是最终通用方案的部分包括：

- rerank 中对解释类问题偏好 `abstract / introduction / overview / conclusion`
- rerank 中压制 `references / appendix / experiments / ablation`
- 对安装/下载/代码型块的 penalty
- citation selection 最后用字符串 marker 做过滤

这些规则不是针对某个具体 PDF 写死的，但它们本质上仍然是经验性偏置，而不是纯结构化规则。

因此当前 RAG 的更准确判断是：

- **主架构可用**
- **工程上已经够支撑下一阶段 agent 开发**
- **但 retrieval / citation 仍未达到完全通用、完全结构驱动的最终形态**


## 真实验证与当前 baseline

### 验证原则

当前阶段的判断以真实数据为准，不以 toy case 作为质量结论。

RAG 验证产物统一保留在：

- `.artifacts/runs/<case-name>/`

### x02

`x02` 主要用于检查默认 `naive` PDF chunking 是否尊重 `MinerU` 结构。

当前基线：

- [x02-naive-structure-check manifest](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/x02-naive-structure-check/manifest.json)
- [x02-naive-structure-check inspect.log](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/x02-naive-structure-check/inspect.log)

已确认的改善：

- `before_chunk_count=8`
- `after_chunk_count=14`
- 首页目录不再和正文首段混成一个 chunk
- `主观能动性和客观规律性的关系` 这类查询，chunk 的 section path 与正文归属比之前更干净

当前结论：

- `MinerU` 解析结果本身基本可用
- 真正的问题在于默认 `naive` chunking 之前不够尊重结构
- 这一点已经有一轮明显修正，但还没有完全打磨结束

对应提交：

- `6c01be7 fix: respect mineru structure in naive pdf chunking`

### paper

论文样本当前用于检验：

- retrieval 首屏排序
- 对解释性问题的引用质量

当前基线：

- [paper-multi-pdf-check manifest](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/paper-multi-pdf-check/manifest.json)
- [paper retrieve check v2](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/20260502-001935-paper-milvus-retrieve-check-v2/query-01.json)
- [paper chat check v2](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/20260502-002254-paper-milvus-chat-check-v2/turn-01.json)

已确认的改善：

- 之前 `What problem does DFlash solve?` 的 top hit 容易落到 `Ablation Study`
- rerank merge 修正后，`Abstract / Introduction` 能进入首要引用
- 最终回答已能围绕论文真正的问题定义来组织解释

当前仍存在的问题：

- `Conclusion` 仍然偏高
- 当前这部分改善里仍有启发式 section prior 的贡献

### tcm

中医资料样本当前用于检验：

- 中文解释性问题
- 资料较少时 grounded answer 的质量
- noisy citation 是否泄露到最终回答

当前基线：

- [tcm-multi-pdf-check manifest](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/tcm-multi-pdf-check/manifest.json)
- [tcm retrieve check v3](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/20260502-002202-tcm-milvus-retrieve-check-v3/query-01.json)
- [tcm chat check v3](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/20260502-003822-tcm-milvus-chat-check-v3/turn-02.json)

已确认的改善：

- 之前最终引用会混入 `模型下载`
- 当前 `模型下载` 已不再进入最终 citations
- 在资料不多时，回答允许做“明确标注为解释性补充”的延展，不再完全僵硬

当前仍存在的问题：

- `部分内容展示` 这类 chunk 仍有可能进入引用
- 说明 citation 清洗虽然有效，但还没有完全结构化


## 当前测试基线

当前分支上至少做过下面这组测试验证：

```bash
/home/wdx/miniconda3/envs/zhishu/bin/pytest tests/test_embeddings.py tests/test_query_processing.py tests/test_retrieval_preview.py tests/test_retrieval_space_api.py tests/test_controlled_agent_loop.py tests/test_space_chat_api.py tests/test_file_store_space_kb.py -q
```

以及后续 focused 回归：

```bash
/home/wdx/miniconda3/envs/zhishu/bin/pytest tests/test_controlled_agent_loop.py tests/test_query_processing.py tests/test_retrieval_preview.py tests/test_space_chat_api.py -q
```

这些测试只能作为回归保护，不能替代真实 PDF 质量验证。


## 当前结论

对当前阶段的判断如下：

- 当前 RAG 已经不是“明显不可用”的状态
- 对真实 PDF 的 parse / chunk / retrieve / grounded chat 已形成可跑通闭环
- 当前效果已经足够支撑下一步 agent 开发
- 但它仍然只是“阶段性可用 baseline”，不是最终完成态

更准确地说：

- **可以暂停继续深挖 RAG，把工作重心转到 agent**
- **但不能把当前 RAG 误判为已经完全收尾**


## 当前遗留问题

后续继续接手时，需要明确这些风险仍然存在：

### 1. chunking 仍未完全吃透 MinerU 结构

虽然 `x02` 上已经比之前好很多，但默认 `naive` 路线仍然只是第一轮修正：

- front matter / toc / cover / metadata 仍可能残留
- 一些 section 边界还不够干净
- 不同 PDF 风格下的稳健性还未充分验证

### 2. rerank 仍依赖启发式偏置

当前排序效果提升部分来自经验规则，而不是完全来自结构标签与统一语义建模。

这意味着：

- 当前结果“够用”
- 但可解释性与通用性都还不够强

### 3. citation filter 仍是字符串级兜底

这层过滤短期有效，但不是最终方案。

更理想的方向应是：

- 在 chunk 阶段给 chunk 产出明确 role / section class
- retrieval 与 citation selection 直接基于结构标签工作

### 4. 本地 MinerU 服务并非始终可用

这一轮部分真实验证依赖已有 MinerU artifacts 复建，而不是每次重新解析。

这意味着当前 baseline 是可信的，但后续如要继续优化 chunking，仍应尽量恢复：

- fresh parse
- fresh chunk
- fresh retrieval validation


## 下一步策略

### 短期建议

当前建议先把重心转向 agent 主线，而不是继续在这轮里深挖 RAG：

- 会话上下文保留
- 工具调用记录
- `space -> kb -> session` 下的 agent 编排
- grounded answer 与 tool invocation 的组合链路

原因很简单：

- 现在的 RAG 已经够用来支撑 agent 开发
- 再继续花大量时间调 retrieval，短期收益开始下降

### 如果未来继续优化 RAG

后续如果回头继续打磨 RAG，优先级建议如下：

1. 继续把 PDF chunking 改成更尊重 `MinerU` 结构
2. 把当前 query-time 启发式下沉成 chunk-time 结构标签
3. 用更多真实 PDF 复核 chunk 与 retrieval，而不是只看测试与分数
4. 明确新的 baseline artifacts，再固定文档

建议的改造方向不是“继续加词表”，而是：

- `chunk role classification`
- `front_matter / toc / body / appendix / setup / code_example / reference`
- rerank / citation 基于 role 和 section metadata，而不是最后再字符串猜测


## 交接说明

如果后续有人接手 RAG 模块，建议先看：

- [RAG 模块过程文档](./rag.md)
- [Space-KB Agent Closure Design](/home/wdx/Project/zhishu/docs/superpowers/specs/2026-05-01-space-kb-agent-closure-design.md)
- `refactor/space-kb-closure` 上最近几个提交：
  - `6c01be7 fix: respect mineru structure in naive pdf chunking`
  - `3bf66ac refactor: allow explanatory grounded answers`
  - `c69e7f1 fix: default chat retrieval to milvus`
  - `502cc78 fix: separate embedding provider endpoint config`
  - `6e58112 fix: tighten retrieval rerank ordering`
  - `4a1e110 fix: filter noisy chat citations`

以及对应 artifacts：

- [x02-naive-structure-check](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/x02-naive-structure-check/manifest.json)
- [paper-multi-pdf-check](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/paper-multi-pdf-check/manifest.json)
- [tcm-multi-pdf-check](/home/wdx/Project/zhishu/.worktrees/space-kb-closure/.artifacts/runs/tcm-multi-pdf-check/manifest.json)

这几组内容足够作为后续继续优化 RAG 或切换到 agent 开发的接手基线。
