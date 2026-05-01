from zhishu.application.retrieval.query_processing import rerank_candidates


def test_rerank_candidates_demotes_heading_only_chunks_for_problem_queries() -> None:
    candidates = [
        {
            "chunk_id": "heading_only",
            "text": "5. Experiments\n5.1. Instruct Models\n5.2. Reasoning Models\n5.4. Ablation Study",
            "title": "DFlash",
            "section_path": [
                "5. Experiments",
                "5.4. Ablation Study",
            ],
            "metadata": {
                "content_ltks": "5 experiments 5 1 instruct models 5 2 reasoning models 5 4 ablation study",
                "content_sm_ltks": "5 experiments 5 1 instruct models 5 2 reasoning models 5 4 ablation study",
                "path_text": "5. Experiments > 5.4. Ablation Study",
            },
            "score": 0.62,
        },
        {
            "chunk_id": "intro",
            "text": "Autoregressive large language models require sequential decoding, which causes high inference latency. DFlash addresses this bottleneck with parallel block drafting.",
            "title": "DFlash",
            "section_path": [
                "Abstract",
                "1. Introduction",
            ],
            "metadata": {
                "content_ltks": "autoregressive large language models require sequential decoding which causes high inference latency dflash addresses this bottleneck with parallel block drafting",
                "content_sm_ltks": "autoregressive large language models require sequential decoding which causes high inference latency dflash addresses this bottleneck with parallel block drafting",
                "path_text": "Abstract > 1. Introduction",
            },
            "score": 0.41,
        },
    ]

    reranked = rerank_candidates(
        query="What problem does DFlash solve?",
        query_keywords=["what", "problem", "dflash", "solve"],
        candidates=candidates,
    )

    assert reranked[0]["chunk_id"] == "intro"


def test_rerank_candidates_demotes_code_heavy_chunks_for_explanatory_queries() -> None:
    candidates = [
        {
            "chunk_id": "download",
            "text": "四、模型下载\n4.1 下载 Embedding 模型权重\n# !pip install modelscope\nfrom modelscope import snapshot_download",
            "title": "RAG 项目实战",
            "section_path": [
                "四、模型下载",
                "4.1 下载 Embedding 模型权重",
            ],
            "metadata": {
                "content_ltks": "模型 下载 embedding 模型 权重 pip install modelscope from modelscope import snapshot_download",
                "content_sm_ltks": "模型 下载 embedding 模型 权重 pip install modelscope from modelscope import snapshot_download",
                "path_text": "四、模型下载 > 4.1 下载 Embedding 模型权重",
            },
            "score": 0.75,
        },
        {
            "chunk_id": "concept",
            "text": "大语言模型（LLM）是概率生成系统。RAG 通过检索的方法来增强生成模型的能力，并基于检索出的文档片段进行回复。",
            "title": "RAG 项目实战",
            "section_path": [
                "一、RAG 技术概述",
                "1. 大模型目前固有的局限性",
            ],
            "metadata": {
                "content_ltks": "大语言模型 llm 是 概率 生成 系统 rag 通过 检索 的 方法 来 增强 生成 模型 的 能力 并 基于 检索 出 的 文档 片段 进行 回复",
                "content_sm_ltks": "大语言模型 llm 是 概率 生成 系统 rag 通过 检索 的 方法 来 增强 生成 模型 的 能力 并 基于 检索 出 的 文档 片段 进行 回复",
                "path_text": "一、RAG 技术概述 > 1. 大模型目前固有的局限性",
            },
            "score": 0.72,
        },
    ]

    reranked = rerank_candidates(
        query="资料不多的前提下，继续解释它为什么能缓解大模型局限性。",
        query_keywords=["资料不多", "解释", "缓解", "大模型", "局限性"],
        candidates=candidates,
    )

    assert reranked[0]["chunk_id"] == "concept"


def test_rerank_candidates_demotes_setup_chunks_even_when_base_score_is_higher() -> None:
    candidates = [
        {
            "chunk_id": "download",
            "text": "四、模型下载\n4.1 下载 Embedding 模型权重\n4.2 下载 LLM 大模型权重\nIn [ ]: # 安装 modelscope\n# !pip install modelscope\nfrom modelscope import snapshot_download\n# model_id 模型的id\n# cache_dir 缓存到本地的路径",
            "title": "RAG 项目实战",
            "section_path": [
                "四、模型下载",
                "4.1 下载 Embedding 模型权重",
                "4.2 下载 LLM 大模型权重",
            ],
            "metadata": {
                "content_ltks": "模型 下载 embedding 模型 权重 llm 大模型 权重 pip install modelscope from modelscope import snapshot_download model_id cache_dir 缓存 到 本地 路径",
                "content_sm_ltks": "模型 下载 embedding 模型 权重 llm 大模型 权重 pip install modelscope from modelscope import snapshot_download model_id cache_dir 缓存 到 本地 路径",
                "path_text": "四、模型下载 > 4.1 下载 Embedding 模型权重 > 4.2 下载 LLM 大模型权重",
            },
            "score": 0.7525,
        },
        {
            "chunk_id": "concept",
            "text": "一、 RAG 技术概述\n1. 大模型目前固有的局限性\n大语言模型（LLM）是概率生成系统",
            "title": "RAG 项目实战",
            "section_path": [
                "一、RAG 技术概述",
                "1. 大模型目前固有的局限性",
            ],
            "metadata": {
                "content_ltks": "大语言模型 llm 是 概率 生成 系统 rag 技术 概述 大模型 目前 固有 局限性",
                "content_sm_ltks": "大语言模型 llm 是 概率 生成 系统 rag 技术 概述 大模型 目前 固有 局限性",
                "path_text": "一、RAG 技术概述 > 1. 大模型目前固有的局限性",
            },
            "score": 0.8506,
        },
        {
            "chunk_id": "rag_definition",
            "text": "2. 什么是 RAG？\nRAG（Retrieval Augmented Generation）顾名思义，通过检索的方法来增强生成模型的能力。",
            "title": "RAG 项目实战",
            "section_path": ["2. 什么是 RAG？"],
            "metadata": {
                "content_ltks": "rag retrieval augmented generation 通过 检索 方法 增强 生成 模型 能力",
                "content_sm_ltks": "rag retrieval augmented generation 通过 检索 方法 增强 生成 模型 能力",
                "path_text": "2. 什么是 RAG？",
            },
            "score": 0.7844,
        },
    ]

    reranked = rerank_candidates(
        query="资料不多的前提下，继续解释它为什么能缓解大模型局限性。",
        query_keywords=["资料", "不多", "继续", "解释", "为什么", "缓解", "大模型", "局限性"],
        candidates=candidates,
    )

    assert reranked[-1]["chunk_id"] == "download"


def test_rerank_candidates_demotes_display_sections_for_explanatory_queries() -> None:
    candidates = [
        {
            "chunk_id": "display",
            "text": "部分内容展示：\n4.1.1.2.1\n气机阻滞证 syndrome/pattern of obstructed qi movement\n4.1.1.2.1.1\n气机郁滞证 syndrome/pattern of qi activity stagnation",
            "title": "RAG 项目实战",
            "section_path": [
                "五、构建中医临床诊疗术语证候问答",
                "1. 语料准备",
                "部分内容展示：",
            ],
            "metadata": {
                "content_ltks": "部分 内容 展示 气机阻滞证 syndrome pattern obstructed qi movement 气机郁滞证 syndrome pattern qi activity stagnation",
                "content_sm_ltks": "部分 内容 展示 气机阻滞证 syndrome pattern obstructed qi movement 气机郁滞证 syndrome pattern qi activity stagnation",
                "path_text": "五、构建中医临床诊疗术语证候问答 > 1. 语料准备 > 部分内容展示：",
            },
            "score": 0.6948,
        },
        {
            "chunk_id": "definition",
            "text": "2. 什么是 RAG？\nRAG（Retrieval Augmented Generation）顾名思义，通过检索的方法来增强生成模型的能力。",
            "title": "RAG 项目实战",
            "section_path": ["2. 什么是 RAG？"],
            "metadata": {
                "content_ltks": "rag retrieval augmented generation 通过 检索 方法 增强 生成 模型 能力",
                "content_sm_ltks": "rag retrieval augmented generation 通过 检索 方法 增强 生成 模型 能力",
                "path_text": "2. 什么是 RAG？",
            },
            "score": 0.7844,
        },
    ]

    reranked = rerank_candidates(
        query="资料不多的前提下，继续解释它为什么能缓解大模型局限性。",
        query_keywords=["资料", "不多", "继续", "解释", "为什么", "缓解", "大模型", "局限性"],
        candidates=candidates,
    )

    assert reranked[0]["chunk_id"] == "definition"
