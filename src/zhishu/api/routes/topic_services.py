from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sse_starlette.sse import EventSourceResponse

from zhishu.api.dependencies import get_agent_loop, get_file_store
from zhishu.api.schemas import (
    ChatRequest,
    ChatSessionDetailResponse,
    ChatSessionResponse,
    MemoryRefreshRequest,
    ReportGenerateRequest,
)
from zhishu.application.chat.topic_chat import (
    chat_on_topic,
    get_topic_chat_session_detail,
    list_topic_chat_sessions,
    stream_chat_on_topic,
)
from zhishu.application.memory.topic_memory import get_topic_memory, refresh_topic_memory
from zhishu.application.reports.reporting import generate_stage_report, list_stage_reports
from zhishu.application.retrieval.preview import preview_topic_retrieval
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["topic-services"])


@router.post("/topics/{topic_id}/chat")
async def topic_chat(
    topic_id: str,
    payload: ChatRequest,
    store: FileStore = Depends(get_file_store),
    agent_loop=Depends(get_agent_loop),
) -> dict[str, Any]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return await chat_on_topic(
        store=store,
        topic_id=topic_id,
        query=payload.query,
        agent_loop=agent_loop,
        top_k=payload.top_k,
        tags=payload.tags,
        source_ids=payload.source_ids,
        session_id=payload.session_id,
        preview_fn=preview_topic_retrieval,
    )


@router.post("/topics/{topic_id}/chat/stream")
async def topic_chat_stream(
    topic_id: str,
    payload: ChatRequest,
    store: FileStore = Depends(get_file_store),
    agent_loop=Depends(get_agent_loop),
) -> EventSourceResponse:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return EventSourceResponse(
        stream_chat_on_topic(
            store=store,
            topic_id=topic_id,
            query=payload.query,
            agent_loop=agent_loop,
            top_k=payload.top_k,
            tags=payload.tags,
            source_ids=payload.source_ids,
            session_id=payload.session_id,
            preview_fn=preview_topic_retrieval,
        )
    )


@router.get("/topics/{topic_id}/chat/sessions", response_model=list[ChatSessionResponse])
async def topic_chat_sessions(
    topic_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[dict[str, Any]]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return list_topic_chat_sessions(store=store, topic_id=topic_id)


@router.get(
    "/topics/{topic_id}/chat/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
)
async def topic_chat_session_detail(
    topic_id: str,
    session_id: str,
    store: FileStore = Depends(get_file_store),
) -> dict[str, Any]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    detail = get_topic_chat_session_detail(
        store=store,
        topic_id=topic_id,
        session_id=session_id,
    )
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return detail


@router.get("/topics/{topic_id}/memory")
async def read_topic_memory(
    topic_id: str,
    store: FileStore = Depends(get_file_store),
) -> dict[str, Any]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return asdict(get_topic_memory(store=store, topic_id=topic_id))


@router.post("/topics/{topic_id}/memory/refresh")
async def refresh_memory(
    topic_id: str,
    payload: MemoryRefreshRequest,
    store: FileStore = Depends(get_file_store),
    agent_loop=Depends(get_agent_loop),
) -> dict[str, Any]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    memory = await refresh_topic_memory(
        store=store,
        topic_id=topic_id,
        agent_loop=agent_loop,
        source_ids=payload.source_ids,
        max_chunks=payload.max_chunks,
    )
    return asdict(memory)


@router.get("/topics/{topic_id}/reports")
async def read_reports(
    topic_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[dict[str, Any]]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return [asdict(report) for report in list_stage_reports(store=store, topic_id=topic_id)]


@router.post("/topics/{topic_id}/reports/generate")
async def generate_report(
    topic_id: str,
    payload: ReportGenerateRequest,
    store: FileStore = Depends(get_file_store),
    agent_loop=Depends(get_agent_loop),
) -> dict[str, Any]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    report = await generate_stage_report(
        store=store,
        topic_id=topic_id,
        agent_loop=agent_loop,
        source_ids=payload.source_ids,
        max_chunks=payload.max_chunks,
    )
    return asdict(report)
