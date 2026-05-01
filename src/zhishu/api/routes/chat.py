from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from zhishu.api.dependencies import get_agent_loop, get_file_store
from zhishu.api.schemas import ChatRequest, ChatSessionDetailResponse, ChatSessionResponse
from zhishu.application.chat.space_chat import (
    chat_in_space,
    get_space_chat_session_detail,
    list_space_chat_sessions,
)
from zhishu.infrastructure.embeddings.openai_provider import EmbeddingConfigurationError
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import MilvusConfigurationError

router = APIRouter(tags=["chat"])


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
