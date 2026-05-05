from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from zhishu.api.dependencies import (
    get_embedding_provider,
    get_file_store,
    get_query_enhancer,
    get_reranker,
    get_vector_store,
)
from zhishu.api.schemas import RetrievePreviewRequest
from zhishu.application.retrieval.preview import preview_space_retrieval
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["retrieval"])


@router.post("/spaces/{space_id}/retrieve-preview")
async def retrieve_preview(
    request: Request,
    space_id: str,
    payload: RetrievePreviewRequest,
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
                    kb_ids=payload.kb_ids,
                    query=payload.query,
                    top_k=payload.top_k,
                    tags=payload.tags,
                    source_ids=payload.source_ids,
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
                    kb_ids=payload.kb_ids,
                    query=payload.query,
                    top_k=payload.top_k,
                    tags=payload.tags,
                    source_ids=payload.source_ids,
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
            kb_ids=payload.kb_ids,
            query=payload.query,
            top_k=payload.top_k,
            tags=payload.tags,
            source_ids=payload.source_ids,
            retrieval_mode=payload.retrieval_mode,
            query_enhancer=_resolve_dependency(request, get_query_enhancer),
            reranker=_resolve_dependency(request, get_reranker),
        )
    )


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
