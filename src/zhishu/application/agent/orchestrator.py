from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from zhishu.application.agent.context_builder import ContextBuilder
from zhishu.application.agent.intent_router import IntentRouter
from zhishu.application.agent.tool_registry import AgentToolRegistry
from zhishu.core.time import utc_now


@dataclass(slots=True)
class SpaceTurnResult:
    answer: str
    grounded: bool
    rewritten_query: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    retrieval: dict[str, Any] = field(default_factory=dict)
    tool_traces: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""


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

    async def answer_space_chat(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        rewritten_query: str,
        evidence: list[dict[str, Any]],
    ) -> str:
        intent = self.intent_router.route(query)
        messages = self.context_builder.build_space_chat_messages(
            space_id=space_id,
            session_id=session_id,
            query=query,
            rewritten_query=rewritten_query,
            intent=intent,
            tools=self.tool_registry.list_tools(),
            evidence=evidence,
        )
        return await self.llm.complete(messages)

    async def run_space_turn(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        history: list[dict[str, Any]],
        session_summary: str,
        kb_ids: list[str] | None,
        tags: list[str] | None = None,
        source_ids: list[str] | None,
        retrieval_mode: str = "lexical",
        top_k: int = 5,
    ) -> SpaceTurnResult:
        tool_definitions = self.tool_registry.list_tool_definitions()
        if self._should_answer_directly(query):
            messages = self.context_builder.build_direct_space_messages(
                space_id=space_id,
                session_id=session_id,
                query=query,
                history=history,
                session_summary=session_summary,
                tools=tool_definitions,
            )
            answer = (await self.llm.complete(messages)).strip()
            return SpaceTurnResult(
                answer=answer,
                grounded=False,
                rewritten_query=query,
                summary=self._summarize_session(
                    query=query,
                    answer=answer,
                    prior_summary=session_summary,
                ),
            )

        tool_result = await self.tool_registry.execute(
            "retrieve_knowledge",
            space_id=space_id,
            session_id=session_id,
            query=query,
            kb_ids=kb_ids or [],
            tags=tags or [],
            source_ids=source_ids or [],
            retrieval_mode=retrieval_mode,
            top_k=top_k,
        )
        trace = {
            "trace_id": f"trace_{utc_now().strftime('%Y%m%d%H%M%S%f')}",
            "space_id": space_id,
            "session_id": session_id,
            "tool_name": "retrieve_knowledge",
            "arguments": {
                "query": query,
                "kb_ids": kb_ids or [],
                "source_ids": source_ids or [],
                "top_k": top_k,
            },
            "result_digest": {
                "rewritten_query": tool_result.get("rewritten_query", query),
                "retrieval": tool_result.get("retrieval", {}),
            },
            "citations": list(tool_result.get("citations") or []),
            "created_at": utc_now().isoformat(),
        }
        messages = self.context_builder.build_grounded_space_messages(
            space_id=space_id,
            session_id=session_id,
            query=query,
            history=history,
            session_summary=session_summary,
            tools=tool_definitions,
            tool_result=tool_result,
        )
        answer = (await self.llm.complete(messages)).strip()
        citations = list(tool_result.get("citations") or [])
        return SpaceTurnResult(
            answer=answer,
            grounded=bool(citations),
            rewritten_query=str(tool_result.get("rewritten_query") or query),
            citations=citations,
            retrieval=dict(tool_result.get("retrieval") or {}),
            tool_traces=[trace],
            summary=self._summarize_session(
                query=query,
                answer=answer,
                prior_summary=session_summary,
            ),
        )

    def _should_answer_directly(self, query: str) -> bool:
        normalized = query.strip().lower()
        if not normalized:
            return True
        direct_markers = ("好的", "继续", "ok", "继续吧", "明白", "收到")
        return len(normalized) <= 12 and any(marker in normalized for marker in direct_markers)

    def _summarize_session(self, *, query: str, answer: str, prior_summary: str) -> str:
        parts = [part.strip() for part in (prior_summary, f"latest_user: {query}", f"latest_assistant: {answer}") if part.strip()]
        return "\n".join(parts[-3:])


ConversationOrchestrator = ControlledAgentLoop
