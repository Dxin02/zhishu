import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from zhishu.api.dependencies import get_agent_loop, get_direct_agent_loop, get_file_store
from zhishu.api.schemas import (
    ChatRequest,
    ChatSessionDetailResponse,
    ChatSessionResponse,
    DirectChatRequest,
)
from zhishu.application.chat.space_chat import (
    chat_in_space,
    chat_in_space_stream,
    get_space_chat_session_detail,
    list_space_chat_sessions,
)
from zhishu.infrastructure.embeddings.openai_provider import EmbeddingConfigurationError
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import MilvusConfigurationError

router = APIRouter(tags=["chat"])


@router.post("/chat")
async def direct_chat(
    payload: DirectChatRequest,
    agent_loop=Depends(get_direct_agent_loop),
) -> dict[str, Any]:
    answer = await agent_loop.process_direct(
        content=payload.query,
        history=[item.model_dump() for item in payload.history],
        session_key="direct",
        channel="web",
        chat_id="direct",
    )
    return {"answer": answer}


@router.post("/chat/stream")
async def direct_chat_stream(
    payload: DirectChatRequest,
    agent_loop=Depends(get_direct_agent_loop),
) -> StreamingResponse:
    async def event_stream():
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

        async def on_chunk(chunk: str) -> None:
            await queue.put({"type": "content", "content": chunk})

        async def produce() -> None:
            try:
                if hasattr(agent_loop, "process_direct_stream"):
                    await agent_loop.process_direct_stream(
                        content=payload.query,
                        history=[item.model_dump() for item in payload.history],
                        session_key="direct",
                        channel="web",
                        chat_id="direct",
                        on_chunk=on_chunk,
                    )
                else:
                    answer = await agent_loop.process_direct(
                        content=payload.query,
                        history=[item.model_dump() for item in payload.history],
                        session_key="direct",
                        channel="web",
                        chat_id="direct",
                    )
                    for chunk in answer:
                        await on_chunk(chunk)
            finally:
                await queue.put({"type": "done"})

        task = asyncio.create_task(produce())
        try:
            while True:
                event = await queue.get()
                yield _sse_event(event)
                if event.get("type") == "done":
                    break
        finally:
            await task

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/spaces/{space_id}/chat")
async def space_chat(
    space_id: str,
    payload: ChatRequest,
    store: FileStore = Depends(get_file_store),
    agent_loop=Depends(get_agent_loop),
) -> dict[str, Any]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    try:
        return await chat_in_space(
            store=store,
            space_id=space_id,
            query=payload.query,
            agent_loop=agent_loop,
            kb_ids=payload.kb_ids,
            top_k=payload.top_k,
            tags=payload.tags,
            source_ids=payload.source_ids,
            session_id=payload.session_id,
            retrieval_mode=payload.retrieval_mode,
        )
    except (EmbeddingConfigurationError, MilvusConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/spaces/{space_id}/chat/stream")
async def space_chat_stream(
    space_id: str,
    payload: ChatRequest,
    store: FileStore = Depends(get_file_store),
    agent_loop=Depends(get_agent_loop),
) -> StreamingResponse:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    async def event_stream():
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

        async def on_chunk(chunk: str) -> None:
            await queue.put({"type": "content", "content": chunk})

        async def produce() -> None:
            try:
                result = await chat_in_space_stream(
                    store=store,
                    space_id=space_id,
                    query=payload.query,
                    agent_loop=agent_loop,
                    on_chunk=on_chunk,
                    kb_ids=payload.kb_ids,
                    top_k=payload.top_k,
                    tags=payload.tags,
                    source_ids=payload.source_ids,
                    session_id=payload.session_id,
                    retrieval_mode=payload.retrieval_mode,
                )
                await queue.put(
                    {
                        "type": "meta",
                        "session_id": result.get("session_id"),
                        "grounded": bool(result.get("grounded")),
                        "citations": list(result.get("citations") or []),
                        "retrieval": dict(result.get("retrieval") or {}),
                    }
                )
            except (EmbeddingConfigurationError, MilvusConfigurationError) as exc:
                await queue.put({"type": "error", "detail": str(exc), "status": 503})
            finally:
                await queue.put({"type": "done"})

        task = asyncio.create_task(produce())
        try:
            while True:
                event = await queue.get()
                yield _sse_event(event)
                if event.get("type") == "done":
                    break
        finally:
            await task

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/spaces/{space_id}/chat/sessions", response_model=list[ChatSessionResponse])
async def space_chat_sessions(
    space_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[dict[str, Any]]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    return list_space_chat_sessions(store=store, space_id=space_id)


@router.get(
    "/spaces/{space_id}/chat/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
)
async def space_chat_session_detail(
    space_id: str,
    session_id: str,
    store: FileStore = Depends(get_file_store),
) -> dict[str, Any]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    detail = get_space_chat_session_detail(
        store=store,
        space_id=space_id,
        session_id=session_id,
    )
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return detail


def _sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"


def _stream_answer(answer: str, *, meta: dict[str, Any] | None = None):
    answer = answer or ""
    for chunk in answer:
        yield _sse_event({"type": "content", "content": chunk})
    if meta:
        yield _sse_event(meta)
    yield _sse_event({"type": "done"})
