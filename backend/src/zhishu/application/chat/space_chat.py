from __future__ import annotations

import json
import inspect
import uuid
from dataclasses import asdict
from typing import Any

from zhishu.core.time import utc_now
from zhishu.application.chat.session_summary import build_session_context
from zhishu.domain.sessions import ChatMessage, ChatSession
from zhishu.infrastructure.storage.file_store import FileStore


def _resolve_session_id(session_id: str | None) -> str:
    normalized = (session_id or "").strip()
    return normalized or f"session_{uuid.uuid4().hex[:12]}"


def _message_to_dict(message: ChatMessage) -> dict[str, Any]:
    return asdict(message)


def _session_to_dict(session: ChatSession) -> dict[str, Any]:
    payload = asdict(session)
    payload["messages"] = []
    return payload


def list_space_chat_sessions(*, store: FileStore, space_id: str) -> list[dict[str, Any]]:
    chat_dir = store.spaces_dir / space_id / "chat"
    sessions = []
    if not chat_dir.exists():
        return []
    for session_path in sorted(chat_dir.glob("*/session.json")):
        session = store.get_space_chat_session(space_id, session_path.parent.name)
        if session is not None:
            sessions.append(_session_to_dict(session))
    sessions.sort(key=lambda item: item["updated_at"], reverse=True)
    return sessions


def get_space_chat_session_detail(
    *,
    store: FileStore,
    space_id: str,
    session_id: str,
) -> dict[str, Any] | None:
    session = store.get_space_chat_session(space_id, session_id)
    if session is None:
        return None
    payload = _session_to_dict(session)
    payload["messages"] = [
        _message_to_dict(message)
        for message in store.list_space_chat_messages(space_id, session_id)
    ]
    return payload


async def chat_in_space(
    *,
    store: FileStore,
    space_id: str,
    query: str,
    agent_loop: Any,
    kb_ids: list[str] | None = None,
    top_k: int = 8,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    session_id: str | None = None,
    retrieval_mode: str = "milvus",
) -> dict[str, Any]:
    resolved_session_id = _resolve_session_id(session_id)
    now = utc_now()
    existing = store.get_space_chat_session(space_id, resolved_session_id)
    history_messages = store.list_space_chat_messages(space_id, resolved_session_id)
    session = existing or ChatSession(
        session_id=resolved_session_id,
        space_id=space_id,
        title=query[:80],
        created_at=now,
        updated_at=now,
    )
    store.save_space_chat_session(session)
    session_context = build_session_context(
        summary_text=session.summary,
        messages=history_messages,
    )
    store.save_space_chat_message(
        space_id=space_id,
        session_id=resolved_session_id,
        message=ChatMessage(role="user", content=query, created_at=now),
    )

    result = await agent_loop.run_space_turn(
        space_id=space_id,
        query=query,
        session_id=resolved_session_id,
        history=session_context.history,
        session_summary=session_context.summary.to_text(),
        kb_ids=kb_ids,
        tags=tags,
        source_ids=source_ids,
        retrieval_mode=retrieval_mode,
        top_k=top_k,
    )
    session.summary = result.summary
    session.summary_updated_at = utc_now()
    session.last_user_message_at = now
    session.last_assistant_message_at = utc_now()
    session.updated_at = utc_now()
    if not session.title:
        session.title = query[:80]
    store.save_space_chat_session(session)

    for trace in result.tool_traces:
        store.save_space_chat_tool_trace(
            space_id=space_id,
            session_id=resolved_session_id,
            trace=trace,
        )

    store.save_space_chat_message(
        space_id=space_id,
        session_id=resolved_session_id,
        message=ChatMessage(
            role="assistant",
            content=result.answer,
            created_at=utc_now(),
            metadata={
                "grounded": "true" if result.grounded else "false",
                "citation_count": str(len(result.citations)),
                "citations": json.dumps(result.citations, ensure_ascii=False),
                "tool_trace_ids": ",".join(
                    str(trace["trace_id"]) for trace in result.tool_traces
                ),
            },
        ),
    )
    return {
        "space_id": space_id,
        "session_id": resolved_session_id,
        "query": query,
        "rewritten_query": result.rewritten_query,
        "answer": result.answer,
        "grounded": result.grounded,
        "citations": result.citations,
        "retrieval": result.retrieval,
        "tool_traces": result.tool_traces,
    }


async def chat_in_space_stream(
    *,
    store: FileStore,
    space_id: str,
    query: str,
    agent_loop: Any,
    on_chunk,
    kb_ids: list[str] | None = None,
    top_k: int = 8,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    session_id: str | None = None,
    retrieval_mode: str = "milvus",
) -> dict[str, Any]:
    resolved_session_id = _resolve_session_id(session_id)
    now = utc_now()
    existing = store.get_space_chat_session(space_id, resolved_session_id)
    history_messages = store.list_space_chat_messages(space_id, resolved_session_id)
    session = existing or ChatSession(
        session_id=resolved_session_id,
        space_id=space_id,
        title=query[:80],
        created_at=now,
        updated_at=now,
    )
    store.save_space_chat_session(session)
    session_context = build_session_context(
        summary_text=session.summary,
        messages=history_messages,
    )
    store.save_space_chat_message(
        space_id=space_id,
        session_id=resolved_session_id,
        message=ChatMessage(role="user", content=query, created_at=now),
    )

    stream_runner = getattr(agent_loop, "run_space_turn_stream", None)
    if stream_runner is not None and inspect.iscoroutinefunction(stream_runner):
        result = await stream_runner(
            space_id=space_id,
            query=query,
            session_id=resolved_session_id,
            history=session_context.history,
            session_summary=session_context.summary.to_text(),
            kb_ids=kb_ids,
            on_chunk=on_chunk,
            tags=tags,
            source_ids=source_ids,
            retrieval_mode=retrieval_mode,
            top_k=top_k,
        )
    else:
        result = await agent_loop.run_space_turn(
            space_id=space_id,
            query=query,
            session_id=resolved_session_id,
            history=session_context.history,
            session_summary=session_context.summary.to_text(),
            kb_ids=kb_ids,
            tags=tags,
            source_ids=source_ids,
            retrieval_mode=retrieval_mode,
            top_k=top_k,
        )
        for chunk in result.answer:
            maybe_awaitable = on_chunk(chunk)
            if maybe_awaitable is not None:
                await maybe_awaitable

    session.summary = result.summary
    session.summary_updated_at = utc_now()
    session.last_user_message_at = now
    session.last_assistant_message_at = utc_now()
    session.updated_at = utc_now()
    if not session.title:
        session.title = query[:80]
    store.save_space_chat_session(session)

    for trace in result.tool_traces:
        store.save_space_chat_tool_trace(
            space_id=space_id,
            session_id=resolved_session_id,
            trace=trace,
        )

    store.save_space_chat_message(
        space_id=space_id,
        session_id=resolved_session_id,
        message=ChatMessage(
            role="assistant",
            content=result.answer,
            created_at=utc_now(),
            metadata={
                "grounded": "true" if result.grounded else "false",
                "citation_count": str(len(result.citations)),
                "citations": json.dumps(result.citations, ensure_ascii=False),
                "tool_trace_ids": ",".join(
                    str(trace["trace_id"]) for trace in result.tool_traces
                ),
            },
        ),
    )
    return {
        "space_id": space_id,
        "session_id": resolved_session_id,
        "query": query,
        "rewritten_query": result.rewritten_query,
        "answer": result.answer,
        "grounded": result.grounded,
        "citations": result.citations,
        "retrieval": result.retrieval,
        "tool_traces": result.tool_traces,
    }
