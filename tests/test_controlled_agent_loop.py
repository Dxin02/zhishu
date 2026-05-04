import pytest

from zhishu.application.agent.context_builder import ContextBuilder
from zhishu.application.agent.intent_router import IntentRouter
from zhishu.application.agent.orchestrator import ControlledAgentLoop
from zhishu.application.agent.tools import RetrieveKnowledgeTool
from zhishu.application.agent.tool_registry import AgentToolRegistry
from zhishu.application.chat.session_summary import SessionSummary


class FakeLLM:
    def __init__(self, responses=None) -> None:
        self.messages = []
        self.calls = []
        self.responses = list(responses or ["grounded answer"])

    async def complete(self, messages):
        self.messages = messages
        self.calls.append(messages)
        return self.responses.pop(0)


@pytest.mark.asyncio
async def test_controlled_agent_loop_builds_bounded_space_context() -> None:
    llm = FakeLLM()
    loop = ControlledAgentLoop(
        llm=llm,
        intent_router=IntentRouter(),
        context_builder=ContextBuilder(),
        tool_registry=AgentToolRegistry(),
    )

    result = await loop.answer_space_chat(
        space_id="space_ai",
        session_id="session_001",
        query="帮我总结 attention",
        rewritten_query="attention",
        evidence=[
            {
                "source_id": "src_001",
                "chunk_id": "chunk_001",
                "title": "Transformer",
                "section_path": ["NLP"],
                "citation_anchor": "b1",
                "snippet": "Attention improves long-context modeling.",
            }
        ],
    )

    assert result == "grounded answer"
    rendered = "\n".join(message["content"] for message in llm.messages)
    assert "intent: knowledge_qa" in rendered
    assert "retrieve_knowledge" in rendered
    assert "space_id: space_ai" in rendered
    assert "topic memory" not in rendered
    assert "Attention improves long-context modeling." in rendered


@pytest.mark.asyncio
async def test_process_direct_uses_llm_provider_boundary() -> None:
    llm = FakeLLM()
    loop = ControlledAgentLoop(llm=llm)

    result = await loop.process_direct(content="hello", session_key="s", channel="api", chat_id="c")

    assert result == "grounded answer"
    assert llm.messages[-1] == {"role": "user", "content": "hello"}


def test_tool_registry_exposes_retrieve_knowledge_definition() -> None:
    registry = AgentToolRegistry()

    definitions = registry.list_tool_definitions()

    assert definitions[0]["name"] == "retrieve_knowledge"
    assert "query" in definitions[0]["parameters"]["properties"]


@pytest.mark.asyncio
async def test_tool_registry_executes_registered_tool() -> None:
    class FakeTool:
        name = "retrieve_knowledge"

        @property
        def definition(self):
            return {
                "name": self.name,
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
            }

        async def execute(self, **kwargs):
            return {"rewritten_query": kwargs["query"], "citations": []}

    registry = AgentToolRegistry(tools={"retrieve_knowledge": FakeTool()})
    result = await registry.execute("retrieve_knowledge", query="attention")

    assert result["rewritten_query"] == "attention"


@pytest.mark.asyncio
async def test_controlled_agent_loop_uses_history_summary_and_tool_results() -> None:
    llm = FakeLLM(responses=["grounded answer"])

    async def execute_retrieval(**kwargs):
        assert kwargs["query"] == "主观能动性和客观规律性的关系"
        assert kwargs["retrieval_mode"] == "milvus"
        return {
            "rewritten_query": "主观能动性 客观规律性 关系",
            "citations": [
                {
                    "source_id": "src_001",
                    "chunk_id": "chunk_001",
                    "title": "马原",
                    "section_path": ["唯物论"],
                    "citation_anchor": "b1",
                    "snippet": "主观能动性必须以尊重客观规律为前提。",
                    "score": 0.9,
                }
            ],
            "retrieval": {
                "mode": "lexical",
                "indexed_source_count": 1,
                "indexed_chunk_count": 10,
                "dense_hit_count": 0,
                "sparse_hit_count": 1,
                "reranked_hit_count": 1,
                "used_hit_count": 1,
            },
        }

    registry = AgentToolRegistry(
        tools={"retrieve_knowledge": RetrieveKnowledgeTool(executor=execute_retrieval)}
    )
    loop = ControlledAgentLoop(
        llm=llm,
        intent_router=IntentRouter(),
        context_builder=ContextBuilder(),
        tool_registry=registry,
    )

    result = await loop.run_space_turn(
        space_id="space_ai",
        session_id="session_001",
        query="主观能动性和客观规律性的关系",
        history=[
            {"role": "user", "content": "我们继续马原"},
            {"role": "assistant", "content": "上次看到唯物论"},
        ],
        session_summary="We are studying Marxism notes.",
        kb_ids=["kb_default"],
        source_ids=[],
    )

    assert result.answer == "grounded answer"
    assert result.grounded is True
    assert result.tool_traces[0]["tool_name"] == "retrieve_knowledge"
    rendered = "\n".join(
        message["content"]
        for message in llm.calls[-1]
        if isinstance(message.get("content"), str)
    )
    assert "We are studying Marxism notes." in rendered
    assert "上次看到唯物论" in rendered
    assert "主观能动性必须以尊重客观规律为前提。" in rendered


@pytest.mark.asyncio
async def test_followup_turn_enriches_retrieval_query_from_history() -> None:
    llm = FakeLLM(responses=["grounded answer"])
    captured_kwargs = {}

    async def execute_retrieval(**kwargs):
        captured_kwargs.update(kwargs)
        return {
            "rewritten_query": kwargs["query"],
            "citations": [
                {
                    "source_id": "src_001",
                    "chunk_id": "chunk_001",
                    "title": "DFlash",
                    "section_path": ["Conclusion"],
                    "citation_anchor": "b1",
                    "snippet": "DFlash confines diffusion models to block-level drafting.",
                    "score": 0.9,
                }
            ],
            "retrieval": {"mode": "milvus", "used_hit_count": 1},
        }

    loop = ControlledAgentLoop(
        llm=llm,
        tool_registry=AgentToolRegistry(
            tools={"retrieve_knowledge": RetrieveKnowledgeTool(executor=execute_retrieval)}
        ),
    )

    result = await loop.run_space_turn(
        space_id="space_ai",
        session_id="session_001",
        query="That method you just described: what speedup does it report?",
        history=[
            {"role": "user", "content": "How does DFlash use diffusion models for drafting?"},
            {
                "role": "assistant",
                "content": "DFlash confines diffusion models to block-level drafting.",
            },
        ],
        session_summary="",
        kb_ids=["kb_default"],
        source_ids=[],
        retrieval_mode="milvus",
    )

    assert captured_kwargs["query"].startswith(
        "That method you just described: what speedup does it report?"
    )
    assert "How does DFlash use diffusion models for drafting?" in captured_kwargs["query"]
    assert "Previous user question:" in captured_kwargs["query"]
    assert "block-level drafting" not in captured_kwargs["query"]
    assert result.tool_traces[0]["arguments"]["query"] == captured_kwargs["query"]
    assert result.rewritten_query == captured_kwargs["query"]


@pytest.mark.asyncio
async def test_followup_retrieval_query_uses_structured_session_summary() -> None:
    llm = FakeLLM(responses=["grounded answer"])
    captured_kwargs = {}

    async def execute_retrieval(**kwargs):
        captured_kwargs.update(kwargs)
        return {
            "rewritten_query": kwargs["query"],
            "citations": [
                {
                    "source_id": "src_001",
                    "chunk_id": "chunk_speed",
                    "title": "DFlash",
                    "section_path": ["5.1. Instruct Models"],
                    "citation_anchor": "p6#b0090",
                    "snippet": "DFlash reports a 2.4x improvement over EAGLE-3.",
                    "score": 0.9,
                }
            ],
            "retrieval": {"mode": "milvus", "used_hit_count": 1},
        }

    loop = ControlledAgentLoop(
        llm=llm,
        tool_registry=AgentToolRegistry(
            tools={"retrieve_knowledge": RetrieveKnowledgeTool(executor=execute_retrieval)}
        ),
    )
    summary = SessionSummary(
        topic="DFlash",
        current_focus="diffusion drafting",
        active_entities=["DFlash", "EAGLE-3"],
        last_discussed_sections=["5.1. Instruct Models"],
    ).to_text()

    await loop.run_space_turn(
        space_id="space_ai",
        session_id="session_001",
        query="What about its reported speedup?",
        history=[],
        session_summary=summary,
        kb_ids=["kb_default"],
        source_ids=[],
        retrieval_mode="milvus",
    )

    assert "What about its reported speedup?" in captured_kwargs["query"]
    assert "DFlash" in captured_kwargs["query"]
    assert "EAGLE-3" in captured_kwargs["query"]
    assert "5.1. Instruct Models" in captured_kwargs["query"]


@pytest.mark.asyncio
async def test_followup_retrieval_query_prefers_previous_user_over_noisy_summary() -> None:
    llm = FakeLLM(responses=["grounded answer"])
    captured_kwargs = {}

    async def execute_retrieval(**kwargs):
        captured_kwargs.update(kwargs)
        return {
            "rewritten_query": kwargs["query"],
            "citations": [{"chunk_id": "chunk_001", "snippet": "answer", "score": 0.9}],
            "retrieval": {"mode": "milvus", "used_hit_count": 1},
        }

    loop = ControlledAgentLoop(
        llm=llm,
        tool_registry=AgentToolRegistry(
            tools={"retrieve_knowledge": RetrieveKnowledgeTool(executor=execute_retrieval)}
        ),
    )
    noisy_summary = SessionSummary(
        topic="Abstract",
        current_focus="How does it use diffusion models for drafting?",
        active_entities=["PARD", "Conclusion", "Key", "Value"],
        last_discussed_sections=["Acknowledgements > References"],
    ).to_text()

    await loop.run_space_turn(
        space_id="space_ai",
        session_id="session_001",
        query="That method you just described: what speedup does it report compared with EAGLE-3?",
        history=[
            {"role": "user", "content": "How does it use diffusion models for drafting?"},
            {"role": "assistant", "content": "It uses block diffusion for drafting."},
        ],
        session_summary=noisy_summary,
        kb_ids=["kb_default"],
        source_ids=[],
        retrieval_mode="milvus",
    )

    assert "Previous user question: How does it use diffusion models for drafting?" in captured_kwargs["query"]
    assert "Session summary:" not in captured_kwargs["query"]
    assert "Acknowledgements" not in captured_kwargs["query"]


@pytest.mark.asyncio
async def test_controlled_agent_loop_can_answer_without_tool_for_ack_turn() -> None:
    llm = FakeLLM(responses=["好的，我们继续。"])
    loop = ControlledAgentLoop(llm=llm)

    result = await loop.run_space_turn(
        space_id="space_ai",
        session_id="session_001",
        query="好的继续",
        history=[],
        session_summary="",
        kb_ids=[],
        source_ids=[],
    )

    assert result.answer == "好的，我们继续。"
    assert result.tool_traces == []
    assert result.grounded is False


@pytest.mark.asyncio
async def test_grounded_turn_prompt_allows_explanatory_supplement() -> None:
    llm = FakeLLM(responses=["answer"])

    async def execute_retrieval(**kwargs):
        return {
            "rewritten_query": kwargs["query"],
            "citations": [
                {
                    "source_id": "src_001",
                    "chunk_id": "chunk_001",
                    "title": "Transformer",
                    "section_path": ["Attention"],
                    "citation_anchor": "b1",
                    "snippet": "Attention lets the model focus on relevant tokens.",
                    "score": 0.91,
                }
            ],
            "retrieval": {"mode": "lexical", "used_hit_count": 1},
        }

    loop = ControlledAgentLoop(
        llm=llm,
        tool_registry=AgentToolRegistry(
            tools={"retrieve_knowledge": RetrieveKnowledgeTool(executor=execute_retrieval)}
        ),
    )

    await loop.run_space_turn(
        space_id="space_ai",
        session_id="session_001",
        query="资料不多，继续解释 attention 的作用",
        history=[],
        session_summary="",
        kb_ids=["kb_default"],
        source_ids=[],
    )

    rendered = "\n".join(
        message["content"]
        for message in llm.calls[-1]
        if isinstance(message.get("content"), str)
    )
    assert "先给出资料直接支持的结论" in rendered
    assert "再给出基于现有资料的解释性补充" in rendered
    assert "不要把解释性补充伪装成资料原文结论" in rendered


def test_grounded_context_renders_related_hits_for_explanation() -> None:
    builder = ContextBuilder()
    messages = builder.build_grounded_space_messages(
        space_id="space_ai",
        session_id="session_001",
        query="继续解释",
        history=[],
        session_summary="",
        tools=[{"name": "retrieve_knowledge"}],
        tool_result={
            "rewritten_query": "继续解释",
            "citations": [
                {
                    "source_id": "src_001",
                    "chunk_id": "chunk_001",
                    "title": "Transformer",
                    "section_path": ["Attention"],
                    "citation_anchor": "b1",
                    "snippet": "Main citation snippet",
                    "score": 0.9,
                }
            ],
            "related_hits": [
                {
                    "chunk_id": "chunk_002",
                    "title": "Transformer",
                    "section_path": ["Attention"],
                    "snippet": "Neighbor chunk for extra explanation",
                    "score": 0.5,
                }
            ],
        },
    )

    rendered = "\n".join(message["content"] for message in messages)
    assert "补充上下文" in rendered
    assert "Neighbor chunk for extra explanation" in rendered


def test_select_related_hits_prefers_same_section_as_primary_citation() -> None:
    from zhishu.application.agent.tools import select_related_hits

    preview = {
        "reranked_hits": [
            {
                "chunk_id": "chunk_002",
                "title": "x02",
                "section_path": ["34.【马原】唯物论&辩证法"],
                "snippet": "same-section support",
                "score": 0.8,
            },
            {
                "chunk_id": "chunk_003",
                "title": "x02",
                "section_path": ["37.【思修】中国青年"],
                "snippet": "cross-section noise",
                "score": 0.79,
            },
        ]
    }
    citations = [
        {
            "chunk_id": "chunk_001",
            "title": "x02",
            "section_path": ["34.【马原】唯物论&辩证法"],
            "snippet": "primary",
        }
    ]

    related = select_related_hits(preview, citations=citations, limit=2)

    assert [item["chunk_id"] for item in related] == ["chunk_002"]


def test_select_citations_prefers_conceptual_hits_over_setup_and_display_noise() -> None:
    from zhishu.application.agent.tools import select_citations

    preview = {
        "reranked_hits": [
            {
                "chunk_id": "chunk_concept",
                "source_id": "src_001",
                "title": "RAG 项目实战",
                "section_path": ["一、RAG 技术概述", "1. 大模型目前固有的局限性"],
                "citation_anchor": "p1#b0005",
                "snippet": "大语言模型（LLM）是概率生成系统",
                "score": 0.85,
            },
            {
                "chunk_id": "chunk_trace",
                "source_id": "src_001",
                "title": "RAG 项目实战",
                "section_path": ["七、追踪哪些文档片段被检索", "八、RAG 检索底层实现细节"],
                "citation_anchor": "p5#b0111",
                "snippet": "为什么大模型能够根据检索出的文档片段进行回复？",
                "score": 0.80,
            },
            {
                "chunk_id": "chunk_display",
                "source_id": "src_001",
                "title": "RAG 项目实战",
                "section_path": ["五、构建中医临床诊疗术语证候问答", "1. 语料准备", "部分内容展示："],
                "citation_anchor": "p3#b0049",
                "snippet": "部分内容展示：4.1.1.2.1 气机阻滞证 ...",
                "score": 0.69,
            },
            {
                "chunk_id": "chunk_setup",
                "source_id": "src_001",
                "title": "RAG 项目实战",
                "section_path": ["四、模型下载", "4.1 下载 Embedding 模型权重"],
                "citation_anchor": "p2#b0033",
                "snippet": "pip install modelscope",
                "score": 0.68,
            },
        ]
    }

    citations = select_citations(preview, top_k=4)

    assert [item["chunk_id"] for item in citations] == [
        "chunk_concept",
        "chunk_trace",
        "chunk_display",
    ]


def test_select_citations_uses_full_chunk_text_for_grounded_prompt() -> None:
    from zhishu.application.agent.tools import select_citations

    preview = {
        "reranked_hits": [
            {
                "chunk_id": "chunk_speedup",
                "source_id": "src_001",
                "title": "DFlash",
                "section_path": ["5.1. Instruct Models"],
                "citation_anchor": "p6#b0090",
                "snippet": "5.1. Instruct Models\nIn this section, we evaluate DFlash...",
                "text": (
                    "5.1. Instruct Models\n"
                    "In this section, we evaluate DFlash against EAGLE-3. "
                    "DFlash achieves an average speedup of 4.9x over the "
                    "autoregressive baseline, corresponding to a 2.4x improvement "
                    "over EAGLE-3."
                ),
                "score": 0.9,
            }
        ]
    }

    selected = select_citations(preview, top_k=1)

    assert "2.4x improvement over EAGLE-3" in selected[0]["snippet"]


def test_select_citations_prioritizes_query_specific_numeric_evidence() -> None:
    from zhishu.application.agent.tools import select_citations

    preview = {
        "query_analysis": {
            "rewritten_query": "What speedup does DFlash report compared with EAGLE-3?",
            "keywords": ["speedup", "dflash", "eagle", "3"],
        },
        "reranked_hits": [
            {
                "chunk_id": "chunk_abstract",
                "source_id": "src_001",
                "title": "DFlash",
                "section_path": ["Abstract"],
                "citation_anchor": "p1#b0002",
                "text": "DFlash is a speculative decoding framework.",
                "score": 0.95,
            },
            {
                "chunk_id": "chunk_speed",
                "source_id": "src_001",
                "title": "DFlash",
                "section_path": ["5.1. Instruct Models"],
                "citation_anchor": "p6#b0090",
                "text": (
                    "DFlash achieves an average speedup of 4.9x over the "
                    "autoregressive baseline, corresponding to a 2.4x improvement "
                    "over EAGLE-3."
                ),
                "score": 0.72,
            },
        ],
    }

    selected = select_citations(preview, top_k=2)

    assert [item["chunk_id"] for item in selected] == ["chunk_speed", "chunk_abstract"]


def test_select_citations_skips_acknowledgements_and_references() -> None:
    from zhishu.application.agent.tools import select_citations

    preview = {
        "query_analysis": {"rewritten_query": "What problem does DFlash solve?"},
        "reranked_hits": [
            {
                "chunk_id": "chunk_refs",
                "source_id": "src_001",
                "title": "DFlash",
                "section_path": ["Acknowledgements", "References"],
                "citation_anchor": "p9#b0129",
                "text": "Acknowledgements References The authors thank collaborators.",
                "score": 0.99,
            },
            {
                "chunk_id": "chunk_abstract",
                "source_id": "src_001",
                "title": "DFlash",
                "section_path": ["Abstract"],
                "citation_anchor": "p1#b0002",
                "text": "DFlash solves sequential decoding latency with parallel drafting.",
                "score": 0.7,
            },
        ],
    }

    selected = select_citations(preview, top_k=2)

    assert [item["chunk_id"] for item in selected] == ["chunk_abstract"]


def test_select_citations_preserves_media_metadata_for_chat_preview() -> None:
    from zhishu.application.agent.tools import select_citations

    preview = {
        "query_analysis": {
            "rewritten_query": "show me the figure overview",
            "keywords": ["figure", "overview"],
        },
        "reranked_hits": [
            {
                "chunk_id": "chunk_fig_001",
                "source_id": "src_fig",
                "title": "Agent Paper",
                "section_path": ["Overview"],
                "citation_anchor": "p2#b0003",
                "text": "Figure 1 shows the pipeline.",
                "page_no": 2,
                "score": 0.88,
                "metadata": {
                    "doc_type": "image",
                    "asset_refs": ["fig-1.png"],
                    "media_block_type": "figure",
                },
            }
        ],
    }

    selected = select_citations(preview, top_k=1)

    assert selected == [
        {
            "source_id": "src_fig",
            "chunk_id": "chunk_fig_001",
            "title": "Agent Paper",
            "section_path": ["Overview"],
            "citation_anchor": "p2#b0003",
            "snippet": "Figure 1 shows the pipeline.",
            "text": "Figure 1 shows the pipeline.",
            "page_no": 2,
            "score": 0.88,
            "metadata": {
                "doc_type": "image",
                "asset_refs": ["fig-1.png"],
                "media_block_type": "figure",
            },
        }
    ]
