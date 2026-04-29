import pytest

from zhishu.application.agent.context_builder import ContextBuilder
from zhishu.application.agent.intent_router import IntentRouter
from zhishu.application.agent.orchestrator import ControlledAgentLoop
from zhishu.application.agent.tool_registry import AgentToolRegistry
from zhishu.domain.memory import TopicMemory


class FakeLLM:
    def __init__(self) -> None:
        self.messages = []

    async def complete(self, messages):
        self.messages = messages
        return "grounded answer"


@pytest.mark.asyncio
async def test_controlled_agent_loop_builds_bounded_topic_context() -> None:
    llm = FakeLLM()
    loop = ControlledAgentLoop(
        llm=llm,
        intent_router=IntentRouter(),
        context_builder=ContextBuilder(),
        tool_registry=AgentToolRegistry(),
    )

    result = await loop.answer_topic_chat(
        topic_id="topic_ai",
        session_id="session_001",
        query="帮我总结 attention",
        rewritten_query="attention",
        memory=TopicMemory(topic_id="topic_ai", core_concepts=["attention"]),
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
    assert "shell" not in rendered
    assert "core_concepts: attention" in rendered
    assert "Attention improves long-context modeling." in rendered


@pytest.mark.asyncio
async def test_process_direct_uses_llm_provider_boundary() -> None:
    llm = FakeLLM()
    loop = ControlledAgentLoop(llm=llm)

    result = await loop.process_direct(content="hello", session_key="s", channel="api", chat_id="c")

    assert result == "grounded answer"
    assert llm.messages[-1] == {"role": "user", "content": "hello"}
