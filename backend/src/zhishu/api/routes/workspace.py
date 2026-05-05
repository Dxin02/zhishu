from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, Response, StreamingResponse

from zhishu.api.dependencies import (
    get_agent_loop,
    get_embedding_provider,
    get_file_store,
    get_pdf_parser,
    get_query_enhancer,
    get_reranker,
    get_vector_store,
)
from zhishu.api.routes.chat import _sse_event
from zhishu.api.routes.sources import _chunk_response
from zhishu.api.routes.sources import (
    _looks_like_pdf,
    _save_uploaded_pdf,
    _source_response,
)
from zhishu.api.routes.spaces import _kb_response
from zhishu.api.schemas import (
    ChatSessionDetailResponse,
    ChatSessionResponse,
    ChunkResponse,
    SpaceResponse,
    WorkspaceChatRequest,
    WorkspaceOverviewResponse,
    WorkspaceRetrievePreviewRequest,
    WorkspaceSourceDetailResponse,
)
from zhishu.application.chat.space_chat import (
    chat_in_space,
    chat_in_space_stream,
    get_space_chat_session_detail,
    list_space_chat_sessions,
)
from zhishu.application.ingestion.source_import import import_source as run_source_import
from zhishu.application.retrieval.preview import preview_space_retrieval
from zhishu.domain.sources import SourceType
from zhishu.infrastructure.embeddings.openai_provider import EmbeddingConfigurationError, EmbeddingProvider
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import MilvusAdapter, MilvusConfigurationError

router = APIRouter(tags=["workspace"])


@router.get("/workspaces/{space_id}", response_model=WorkspaceOverviewResponse)
async def get_workspace_overview(
    space_id: str,
    store: FileStore = Depends(get_file_store),
) -> WorkspaceOverviewResponse:
    space = store.get_space(space_id)
    if space is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    default_kb = store.get_default_kb(space_id)
    return WorkspaceOverviewResponse(
        space=SpaceResponse(
            **asdict(space),
            default_kb=_kb_response(default_kb) if default_kb else None,
        ),
        sources=[_source_response(source) for source in store.list_sources(space_id=space_id)],
        sessions=[ChatSessionResponse(**session) for session in list_space_chat_sessions(store=store, space_id=space_id)],
    )


@router.post(
    "/workspaces/{space_id}/sources/upload-pdf",
    response_model=WorkspaceOverviewResponse,
    status_code=status.HTTP_201_CREATED,
)
async def workspace_upload_pdf(
    space_id: str,
    title: str = Form(...),
    parser_id: Literal["naive", "book", "paper"] = Form(default="naive"),
    file: UploadFile = File(...),
    store: FileStore = Depends(get_file_store),
    pdf_parser=Depends(get_pdf_parser),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    vector_store: MilvusAdapter = Depends(get_vector_store),
) -> WorkspaceOverviewResponse:
    space = store.get_space(space_id)
    if space is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    default_kb = store.get_default_kb(space_id)
    if default_kb is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Space has no default KB")
    if not title.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Title is required")
    if parser_id not in {"naive", "book", "paper"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid parser_id")
    if not _looks_like_pdf(file):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file must be a PDF")

    upload_path = await _save_uploaded_pdf(store=store, kb_id=default_kb.kb_id, upload=file)
    try:
        _source, _job = run_source_import(
            store=store,
            space_id=default_kb.space_id,
            kb_id=default_kb.kb_id,
            source_type=SourceType.PDF,
            title=title.strip(),
            uri=str(upload_path),
            parser_id=parser_id,
            metadata={
                "uploaded_from": "workspace_api",
                "original_filename": file.filename or upload_path.name,
            },
            pdf_parser=pdf_parser,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return await get_workspace_overview(space_id=space_id, store=store)


@router.post("/workspaces/{space_id}/retrieve-preview")
async def workspace_retrieve_preview(
    request: Request,
    space_id: str,
    payload: WorkspaceRetrievePreviewRequest,
    store: FileStore = Depends(get_file_store),
) -> dict[str, Any]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    if payload.retrieval_mode in {"milvus", "auto"}:
        try:
            embedding_provider = _resolve_dependency(request, get_embedding_provider)
            vector_store = _resolve_dependency(request, get_vector_store)
            query_enhancer = _resolve_dependency(request, get_query_enhancer)
            reranker = _resolve_dependency(request, get_reranker)
            return _public_preview_response(
                preview_space_retrieval(
                    store=store,
                    space_id=space_id,
                    kb_ids=None,
                    query=payload.query,
                    top_k=payload.top_k,
                    retrieval_mode="milvus",
                    embedding_provider=embedding_provider,
                    vector_store=vector_store,
                    query_enhancer=query_enhancer,
                    reranker=reranker,
                )
            )
        except Exception as exc:
            if payload.retrieval_mode == "milvus":
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc
            return _public_preview_response(
                preview_space_retrieval(
                    store=store,
                    space_id=space_id,
                    kb_ids=None,
                    query=payload.query,
                    top_k=payload.top_k,
                    retrieval_mode="auto",
                    query_enhancer=_resolve_dependency(request, get_query_enhancer),
                    reranker=_resolve_dependency(request, get_reranker),
                    fallback_reason=str(exc),
                )
            )

    return _public_preview_response(
        preview_space_retrieval(
            store=store,
            space_id=space_id,
            kb_ids=None,
            query=payload.query,
            top_k=payload.top_k,
            retrieval_mode=payload.retrieval_mode,
            query_enhancer=_resolve_dependency(request, get_query_enhancer),
            reranker=_resolve_dependency(request, get_reranker),
        )
    )


@router.post("/workspaces/{space_id}/chat/stream")
async def workspace_chat_stream(
    space_id: str,
    payload: WorkspaceChatRequest,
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
                    kb_ids=None,
                    top_k=payload.top_k,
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


@router.get(
    "/workspaces/{space_id}/chat/sessions/{session_id}",
    response_model=ChatSessionDetailResponse,
)
async def get_workspace_chat_session(
    space_id: str,
    session_id: str,
    store: FileStore = Depends(get_file_store),
) -> ChatSessionDetailResponse:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    detail = get_space_chat_session_detail(
        store=store,
        space_id=space_id,
        session_id=session_id,
    )
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return ChatSessionDetailResponse(**detail)


@router.delete(
    "/workspaces/{space_id}/chat/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_workspace_chat_session(
    space_id: str,
    session_id: str,
    store: FileStore = Depends(get_file_store),
) -> Response:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    if not store.delete_space_chat_session(space_id, session_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/workspaces/{space_id}/sources/{source_id}/chunks",
    response_model=list[ChunkResponse],
)
async def get_workspace_source_chunks(
    space_id: str,
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[ChunkResponse]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    source = store.get_source(source_id)
    if source is None or source.space_id != space_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return [_chunk_response(chunk) for chunk in store.get_chunks(source_id)]


@router.get(
    "/workspaces/{space_id}/sources/{source_id}",
    response_model=WorkspaceSourceDetailResponse,
)
async def get_workspace_source_detail(
    space_id: str,
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> WorkspaceSourceDetailResponse:
    space = store.get_space(space_id)
    if space is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    source = store.get_source(source_id)
    if source is None or source.space_id != space_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    default_kb = store.get_default_kb(space_id)
    return WorkspaceSourceDetailResponse(
        space=SpaceResponse(
            **asdict(space),
            default_kb=_kb_response(default_kb) if default_kb else None,
        ),
        source=_source_response(source),
        chunks=[_chunk_response(chunk) for chunk in store.get_chunks(source_id)],
    )


@router.delete(
    "/workspaces/{space_id}/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_workspace_source(
    request: Request,
    space_id: str,
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> Response:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    source = store.get_source(source_id)
    if source is None or source.space_id != space_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    if source.kb_id:
        try:
            vector_store = _resolve_dependency(request, get_vector_store)
            vector_store.delete_source(kb_id=source.kb_id, source_id=source_id)
        except MilvusConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
    store.delete_source(source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/workspaces/{space_id}/sources/{source_id}/assets/{asset_ref}")
async def get_workspace_source_asset(
    space_id: str,
    source_id: str,
    asset_ref: str,
    store: FileStore = Depends(get_file_store),
):
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    source = store.get_source(source_id)
    if source is None or source.space_id != space_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    path = store.get_source_asset_path(source_id, asset_ref)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return FileResponse(path)


def _public_preview_response(payload: dict[str, Any]) -> dict[str, Any]:
    hits = payload.get("reranked_hits") or payload.get("hybrid_hits") or []
    return {
        **payload,
        "hits": hits,
        "retrieval": payload.get("index", {}),
    }


def _resolve_dependency(request: Request, dependency):
    override = request.app.dependency_overrides.get(dependency)
    if override is not None:
        return override()
    return dependency()
