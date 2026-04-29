from __future__ import annotations

from typing import Any

from zhishu.application.agent.context_builder import ContextBuilder
from zhishu.application.agent.intent_router import IntentRouter
from zhishu.application.agent.tool_registry import AgentToolRegistry


class ControlledAgentLoop:
    """Coordinates intent routing, context construction, tools, streaming, and persistence."""

    def __init__(
        self,
        *,
        llm,
        intent_router: IntentRouter | None = None,
        context_builder: ContextBuilder | None = None,
        tool_registry: AgentToolRegistry | None = None,
    ) -> None:
        self.llm = llm
        self.intent_router = intent_router or IntentRouter()
        self.context_builder = context_builder or ContextBuilder()
        self.tool_registry = tool_registry or AgentToolRegistry()

    async def process_direct(
        self,
        *,
        content: str,
        session_key: str,
        channel: str,
        chat_id: str,
    ) -> str:
        intent = self.intent_router.route(content)
        messages = self.context_builder.build_direct_messages(
            content=content,
            intent=intent,
            tools=self.tool_registry.list_tools(),
        )
        return await self.llm.complete(messages)

    async def answer_topic_chat(
        self,
        *,
        topic_id: str,
        session_id: str,
        query: str,
        rewritten_query: str,
        memory: Any,
        evidence: list[dict[str, Any]],
    ) -> str:
        intent = self.intent_router.route(query)
        messages = self.context_builder.build_topic_chat_messages(
            topic_id=topic_id,
            session_id=session_id,
            query=query,
            rewritten_query=rewritten_query,
            intent=intent,
            tools=self.tool_registry.list_tools(),
            memory=memory,
            evidence=evidence,
        )
        return await self.llm.complete(messages)


ConversationOrchestrator = ControlledAgentLoop
