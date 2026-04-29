from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Any, Callable

from zhishu.application.memory.topic_memory import get_topic_memory
from zhishu.core.time import utc_now
from zhishu.domain.sessions import ChatMessage, ChatSession
from zhishu.infrastructure.storage.file_store import FileStore


def _resolve_session_id(session_id: str | None) -> str:
    normalized = (session_id or "").strip()
    return normalized or f"session_{uuid.uuid4().hex[:12]}"


def _preview_to_retrieval(
    preview: dict[str, Any],
    citations: list[dict[str, Any]],
) -> dict[str, Any]:
    index = preview.get("index") or {}
    return {
        "mode": index.get("mode", "unknown"),
        "indexed_source_count": int(index.get("indexed_source_count", 0)),
        "indexed_chunk_count": int(index.get("indexed_chunk_count", 0)),
        "dense_hit_count": len(preview.get("dense_hits") or []),
        "sparse_hit_count": len(preview.get("sparse_hits") or []),
        "reranked_hit_count": len(preview.get("reranked_hits") or []),
        "used_hit_count": len(citations),
    }


def _select_citations(preview: dict[str, Any], *, top_k: int) -> list[dict[str, Any]]:
    for key in ("reranked_hits", "sparse_hits", "dense_hits"):
        rows = preview.get(key) or []
        if rows:
            break
    else:
        rows = []

    selected: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()
    for row in rows:
        chunk_id = str(row.get("chunk_id") or "").strip()
        if not chunk_id or chunk_id in seen_chunk_ids:
            continue
        seen_chunk_ids.add(chunk_id)
        selected.append(
            {
                "source_id": row.get("source_id", ""),
                "chunk_id": chunk_id,
                "title": row.get("title", ""),
                "section_path": row.get("section_path") or [],
                "citation_anchor": row.get("citation_anchor"),
                "snippet": row.get("snippet", ""),
                "score": row.get("score", 0.0),
            }
        )
        if len(selected) >= max(min(top_k, 4), 1):
            break
    return selected


def _build_grounded_prompt(
    *,
    topic_id: str,
    query: str,
    rewritten_query: str,
    citations: list[dict[str, Any]],
) -> str:
    evidence_blocks = []
    for index, citation in enumerate(citations, start=1):
        section_path = (
            " > ".join(citation["section_path"])
            if citation["section_path"]
            else "(root)"
        )
        evidence_blocks.append(
            "\n".join(
                [
                    f"[{index}] title: {citation['title'] or '(untitled)'}",
                    f"source_id: {citation['source_id']}",
                    f"chunk_id: {citation['chunk_id']}",
                    f"section_path: {section_path}",
                    f"citation_anchor: {citation['citation_anchor'] or '(none)'}",
                    f"snippet: {citation['snippet']}",
                ]
            )
        )
    return "\n\n".join(
        [
            "你是知枢的资料精读助手。你只能依据给定证据回答，不要补充证据之外的外部知识。",
            "如果证据不足，请明确说明“当前资料不足以支持这个回答”。",
            f"topic_id: {topic_id}",
            f"原始问题: {query}",
            f"检索改写: {rewritten_query}",
            "可用证据如下：",
            "\n\n".join(evidence_blocks),
        ]
    )


def _insufficient_evidence_answer() -> str:
    return (
        "当前资料不足以支持这个回答。请补充资料、放宽筛选条件，"
        "或先查看 retrieve-preview 的命中结果。"
    )


def _normalize_response_text(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "content"):
        return str(getattr(value, "content") or "")
    return str(value)


def _message_to_dict(message: ChatMessage) -> dict[str, Any]:
    return asdict(message)


def _session_to_dict(session: ChatSession) -> dict[str, Any]:
    payload = asdict(session)
    payload["messages"] = []
    return payload


def list_topic_chat_sessions(*, store: FileStore, topic_id: str) -> list[dict[str, Any]]:
    chat_dir = store.topics_dir / topic_id / "chat"
    sessions = []
    if not chat_dir.exists():
        return []
    for session_path in sorted(chat_dir.glob("*/session.json")):
        session = store.get_topic_chat_session(topic_id, session_path.parent.name)
        if session is not None:
            sessions.append(_session_to_dict(session))
    sessions.sort(key=lambda item: item["updated_at"], reverse=True)
    return sessions


def get_topic_chat_session_detail(
    *,
    store: FileStore,
    topic_id: str,
    session_id: str,
) -> dict[str, Any] | None:
    session = store.get_topic_chat_session(topic_id, session_id)
    if session is None:
        return None
    payload = _session_to_dict(session)
    payload["messages"] = [
        _message_to_dict(message)
        for message in store.list_topic_chat_messages(topic_id, session_id)
    ]
    return payload


async def _generate_topic_answer(
    *,
    store: FileStore,
    topic_id: str,
    query: str,
    session_id: str,
    rewritten_query: str,
    citations: list[dict[str, Any]],
    agent_loop: Any,
) -> str:
    if getattr(type(agent_loop), "answer_topic_chat", None) is not None:
        response = await agent_loop.answer_topic_chat(
            topic_id=topic_id,
            session_id=session_id,
            query=query,
            rewritten_query=rewritten_query,
            memory=get_topic_memory(store=store, topic_id=topic_id),
            evidence=citations,
        )
    else:
        prompt = _build_grounded_prompt(
            topic_id=topic_id,
            query=query,
            rewritten_query=rewritten_query,
            citations=citations,
        )
        response = await agent_loop.process_direct(
            content=prompt,
            session_key=f"zhishu:topic:{topic_id}:{session_id}",
            channel="api",
            chat_id=session_id,
        )
    return _normalize_response_text(response).strip() or _insufficient_evidence_answer()


async def chat_on_topic(
    *,
    store: FileStore,
    topic_id: str,
    query: str,
    agent_loop: Any,
    top_k: int = 5,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    session_id: str | None = None,
    preview_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    resolved_session_id = _resolve_session_id(session_id)
    now = utc_now()
    session = ChatSession(
        session_id=resolved_session_id,
        topic_id=topic_id,
        title=query[:80],
        created_at=now,
        updated_at=now,
    )
    user_message = ChatMessage(role="user", content=query, created_at=now)
    store.save_topic_chat_session(session)
    store.save_topic_chat_message(
        topic_id=topic_id,
        session_id=resolved_session_id,
        message=user_message,
    )

    preview = preview_fn(
        store=store,
        topic_id=topic_id,
        query=query,
        top_k=top_k,
        tags=tags,
        source_ids=source_ids,
    )
    rewritten_query = preview.get("rewritten_query", query)
    citations = _select_citations(preview, top_k=top_k)
    retrieval = _preview_to_retrieval(preview, citations)

    if not citations:
        answer = _insufficient_evidence_answer()
        assistant_message = ChatMessage(role="assistant", content=answer, created_at=utc_now())
        store.save_topic_chat_message(
            topic_id=topic_id,
            session_id=resolved_session_id,
            message=assistant_message,
        )
        return {
            "topic_id": topic_id,
            "session_id": resolved_session_id,
            "query": query,
            "rewritten_query": rewritten_query,
            "answer": answer,
            "grounded": False,
            "citations": [],
            "retrieval": retrieval,
        }

    answer = await _generate_topic_answer(
        store=store,
        topic_id=topic_id,
        query=query,
        session_id=resolved_session_id,
        rewritten_query=rewritten_query,
        citations=citations,
        agent_loop=agent_loop,
    )
    assistant_message = ChatMessage(role="assistant", content=answer, created_at=utc_now())
    store.save_topic_chat_message(
        topic_id=topic_id,
        session_id=resolved_session_id,
        message=assistant_message,
    )
    return {
        "topic_id": topic_id,
        "session_id": resolved_session_id,
        "query": query,
        "rewritten_query": rewritten_query,
        "answer": answer,
        "grounded": True,
        "citations": citations,
        "retrieval": retrieval,
    }


def _sse_payload(event: str, data: dict[str, Any]) -> dict[str, str]:
    import json

    return {"event": event, "data": json.dumps(data, ensure_ascii=False, default=str)}


def _split_answer_tokens(answer: str) -> list[str]:
    chunks = [chunk for chunk in answer.split(" ") if chunk]
    if len(chunks) > 1:
        return [
            chunk + (" " if index < len(chunks) - 1 else "")
            for index, chunk in enumerate(chunks)
        ]
    return [answer[index : index + 12] for index in range(0, len(answer), 12)] or [""]


async def stream_chat_on_topic(
    *,
    store: FileStore,
    topic_id: str,
    query: str,
    agent_loop: Any,
    top_k: int = 5,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    session_id: str | None = None,
    preview_fn: Callable[..., dict[str, Any]],
):
    resolved_session_id = _resolve_session_id(session_id)
    now = utc_now()
    session = ChatSession(
        session_id=resolved_session_id,
        topic_id=topic_id,
        title=query[:80],
        created_at=now,
        updated_at=now,
    )
    # 中文注释：会话持久化边界在服务端，SSE 客户端断开也不影响后续 assistant 消息落盘。
    store.save_topic_chat_session(session)
    store.save_topic_chat_message(
        topic_id=topic_id,
        session_id=resolved_session_id,
        message=ChatMessage(role="user", content=query, created_at=now),
    )
    yield _sse_payload("session", {"topic_id": topic_id, "session_id": resolved_session_id})

    try:
        preview = preview_fn(
            store=store,
            topic_id=topic_id,
            query=query,
            top_k=top_k,
            tags=tags,
            source_ids=source_ids,
        )
        rewritten_query = preview.get("rewritten_query", query)
        citations = _select_citations(preview, top_k=top_k)
        retrieval = _preview_to_retrieval(preview, citations)
        yield _sse_payload("retrieval", retrieval)

        grounded = bool(citations)
        if citations:
            answer = await _generate_topic_answer(
                store=store,
                topic_id=topic_id,
                query=query,
                session_id=resolved_session_id,
                rewritten_query=rewritten_query,
                citations=citations,
                agent_loop=agent_loop,
            )
        else:
            answer = _insufficient_evidence_answer()

        store.save_topic_chat_message(
            topic_id=topic_id,
            session_id=resolved_session_id,
            message=ChatMessage(role="assistant", content=answer, created_at=utc_now()),
        )
        for token in _split_answer_tokens(answer):
            yield _sse_payload("token", {"text": token})
        yield _sse_payload("citations", {"citations": citations})
        yield _sse_payload(
            "done",
            {
                "topic_id": topic_id,
                "session_id": resolved_session_id,
                "answer": answer,
                "grounded": grounded,
                "citations": citations,
                "retrieval": retrieval,
            },
        )
    except Exception as exc:
        yield _sse_payload("error", {"message": str(exc)})
