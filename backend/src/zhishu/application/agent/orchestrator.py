from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from zhishu.application.agent.context_builder import ContextBuilder
from zhishu.application.agent.intent_router import IntentRouter
from zhishu.application.agent.tool_registry import AgentToolRegistry
from zhishu.application.chat.session_summary import (
    SessionSummary,
    build_retrieval_hint,
    update_session_summary,
)
from zhishu.core.time import utc_now
from zhishu.infrastructure.llm.openai_provider import StreamingChatLLM


@dataclass(slots=True)
class SpaceTurnResult:
    answer: str
    grounded: bool
    rewritten_query: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    retrieval: dict[str, Any] = field(default_factory=dict)
    tool_traces: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""


@dataclass(slots=True)
class SpaceTurnRoute:
    needs_retrieval: bool
    is_followup: bool = False
    standalone_query: str = ""
    intent_type: str = "general"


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
        history: list[dict[str, str]] | None = None,
        session_key: str,
        channel: str,
        chat_id: str,
    ) -> str:
        intent = self.intent_router.route(content)
        messages = self.context_builder.build_direct_messages(
            content=content,
            history=history,
            intent=intent,
            tools=self.tool_registry.list_tools(),
        )
        return await self.llm.complete(messages)

    async def process_direct_stream(
        self,
        *,
        content: str,
        history: list[dict[str, str]] | None = None,
        session_key: str,
        channel: str,
        chat_id: str,
        on_chunk: Callable[[str], Awaitable[None] | None],
    ) -> str:
        intent = self.intent_router.route(content)
        messages = self.context_builder.build_direct_messages(
            content=content,
            history=history,
            intent=intent,
            tools=self.tool_registry.list_tools(),
        )
        return await self._stream_or_complete(messages, on_chunk=on_chunk)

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
        retrieval_mode: str = "milvus",
        top_k: int = 8,
    ) -> SpaceTurnResult:
        tool_definitions = self.tool_registry.list_tool_definitions()
        session_state = SessionSummary.from_text(session_summary)
        route = await self._route_space_turn(
            query=query,
            history=history,
            session_summary=session_summary,
            tools=tool_definitions,
        )
        if not route.needs_retrieval:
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
                    citations=[],
                ),
            )

        retrieval_query = self._resolve_retrieval_query(
            query=query,
            history=history,
            session_summary=session_state,
            route=route,
        )
        tool_result = await self.tool_registry.execute(
            "retrieve_knowledge",
            space_id=space_id,
            session_id=session_id,
            query=retrieval_query,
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
                "query": retrieval_query,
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
                citations=citations,
            ),
        )

    async def run_space_turn_stream(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        history: list[dict[str, Any]],
        session_summary: str,
        kb_ids: list[str] | None,
        on_chunk: Callable[[str], Awaitable[None] | None],
        tags: list[str] | None = None,
        source_ids: list[str] | None,
        retrieval_mode: str = "milvus",
        top_k: int = 8,
    ) -> SpaceTurnResult:
        tool_definitions = self.tool_registry.list_tool_definitions()
        session_state = SessionSummary.from_text(session_summary)
        route = await self._route_space_turn(
            query=query,
            history=history,
            session_summary=session_summary,
            tools=tool_definitions,
        )
        if not route.needs_retrieval:
            messages = self.context_builder.build_direct_space_messages(
                space_id=space_id,
                session_id=session_id,
                query=query,
                history=history,
                session_summary=session_summary,
                tools=tool_definitions,
            )
            answer = (await self._stream_or_complete(messages, on_chunk=on_chunk)).strip()
            return SpaceTurnResult(
                answer=answer,
                grounded=False,
                rewritten_query=query,
                summary=self._summarize_session(
                    query=query,
                    answer=answer,
                    prior_summary=session_summary,
                    citations=[],
                ),
            )

        retrieval_query = self._resolve_retrieval_query(
            query=query,
            history=history,
            session_summary=session_state,
            route=route,
        )
        tool_result = await self.tool_registry.execute(
            "retrieve_knowledge",
            space_id=space_id,
            session_id=session_id,
            query=retrieval_query,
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
                "query": retrieval_query,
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
        answer = (await self._stream_or_complete(messages, on_chunk=on_chunk)).strip()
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
                citations=citations,
            ),
        )

    def _resolve_retrieval_query(
        self,
        *,
        query: str,
        history: list[dict[str, Any]],
        session_summary: SessionSummary,
        route: SpaceTurnRoute,
    ) -> str:
        standalone_query = " ".join(route.standalone_query.split()).strip()
        if standalone_query:
            return standalone_query
        return self._build_retrieval_query(
            query=query,
            history=history,
            session_summary=session_summary,
        )

    def _build_retrieval_query(
        self,
        *,
        query: str,
        history: list[dict[str, Any]],
        session_summary: SessionSummary,
    ) -> str:
        normalized = " ".join(query.split()).strip()
        if not normalized:
            return query

        summary_hint = build_retrieval_hint(session_summary)
        if not self._looks_like_followup(normalized):
            return query

        prior_user = self._last_history_content(history, role="user")
        context = self._compact_for_retrieval(prior_user, limit=140)
        parts = []
        if context:
            parts.append(f"Previous user question: {context}")
        elif summary_hint:
            parts.append(f"Session summary:\n{summary_hint}")
        if not parts:
            return query
        return f"{normalized}\n" + "\n".join(parts)

    def _looks_like_followup(self, query: str) -> bool:
        lowered = query.lower()
        markers = (
            " it ",
            " its ",
            " this ",
            " that ",
            " method",
            " approach",
            " you just",
            " above",
            "刚才",
            "上面",
            "上述",
            "它",
            "这个",
            "这种",
            "该方法",
            "继续",
        )
        padded = f" {lowered} "
        return any(marker in padded for marker in markers)

    def _last_history_content(self, history: list[dict[str, Any]], *, role: str) -> str:
        for item in reversed(history):
            if item.get("role") != role:
                continue
            content = str(item.get("content") or "").strip()
            if content:
                return content
        return ""

    def _compact_for_retrieval(self, content: str, *, limit: int) -> str:
        compacted = " ".join(content.split()).strip()
        if not compacted:
            return ""
        if len(compacted) <= limit:
            return compacted
        return compacted[:limit].rstrip()

    async def _route_space_turn(
        self,
        *,
        query: str,
        history: list[dict[str, Any]],
        session_summary: str,
        tools: list[dict[str, Any]],
    ) -> SpaceTurnRoute:
        normalized = query.strip().lower()
        if not normalized:
            return SpaceTurnRoute(needs_retrieval=False, intent_type="continuation")
        direct_markers = ("好的", "继续", "ok", "继续吧", "明白", "收到")
        if len(normalized) <= 8 and any(marker in normalized for marker in direct_markers):
            return SpaceTurnRoute(needs_retrieval=False, intent_type="continuation")

        messages = self.context_builder.build_route_messages(
            query=query,
            history=history,
            session_summary=session_summary,
            tools=tools,
        )
        decision = (await self.llm.complete(messages)).strip()
        return self._parse_route_decision(query=query, content=decision)

    def _parse_route_decision(self, *, query: str, content: str) -> SpaceTurnRoute:
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            lowered = content.lower()
            if "direct_continue" in lowered:
                return SpaceTurnRoute(needs_retrieval=False, intent_type="continuation")
            return SpaceTurnRoute(needs_retrieval=True, standalone_query="", intent_type="fact_lookup")

        needs_retrieval = bool(payload.get("needs_retrieval", True))
        standalone_query = " ".join(str(payload.get("standalone_query") or "").split()).strip()
        intent_type = str(payload.get("intent_type") or "general").strip() or "general"
        is_followup = bool(payload.get("is_followup", False))
        if not standalone_query and needs_retrieval:
            standalone_query = query
        return SpaceTurnRoute(
            needs_retrieval=needs_retrieval,
            is_followup=is_followup,
            standalone_query=standalone_query,
            intent_type=intent_type,
        )

    def _summarize_session(
        self,
        *,
        query: str,
        answer: str,
        prior_summary: str,
        citations: list[dict[str, Any]],
    ) -> str:
        return update_session_summary(
            prior=SessionSummary.from_text(prior_summary),
            query=query,
            answer=answer,
            citations=citations,
        ).to_text()

    async def _stream_or_complete(
        self,
        messages: list[dict[str, Any]],
        *,
        on_chunk: Callable[[str], Awaitable[None] | None],
    ) -> str:
        if isinstance(self.llm, StreamingChatLLM):
            return await self.llm.stream_complete(messages, on_chunk)
        answer = await self.llm.complete(messages)
        for chunk in answer:
            maybe_awaitable = on_chunk(chunk)
            if maybe_awaitable is not None:
                await maybe_awaitable
        return answer


ConversationOrchestrator = ControlledAgentLoop
