from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from zhishu.api.dependencies import get_embedding_provider, get_file_store, get_vector_store
from zhishu.api.schemas import RetrievePreviewRequest
from zhishu.application.retrieval.preview import preview_topic_retrieval
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["retrieval"])


@router.post("/topics/{topic_id}/retrieve-preview")
async def retrieve_preview(
    request: Request,
    topic_id: str,
    payload: RetrievePreviewRequest,
    store: FileStore = Depends(get_file_store),
) -> dict[str, Any]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    if payload.retrieval_mode in {"milvus", "auto"}:
        try:
            embedding_provider = _resolve_dependency(request, get_embedding_provider)
            vector_store = _resolve_dependency(request, get_vector_store)
            return preview_topic_retrieval(
                store=store,
                topic_id=topic_id,
                query=payload.query,
                top_k=payload.top_k,
                tags=payload.tags,
                source_ids=payload.source_ids,
                retrieval_mode="milvus",
                embedding_provider=embedding_provider,
                vector_store=vector_store,
            )
        except Exception as exc:
            if payload.retrieval_mode == "milvus":
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc
            return preview_topic_retrieval(
                store=store,
                topic_id=topic_id,
                query=payload.query,
                top_k=payload.top_k,
                tags=payload.tags,
                source_ids=payload.source_ids,
                retrieval_mode="auto",
                fallback_reason=str(exc),
            )

    return preview_topic_retrieval(
        store=store,
        topic_id=topic_id,
        query=payload.query,
        top_k=payload.top_k,
        tags=payload.tags,
        source_ids=payload.source_ids,
        retrieval_mode=payload.retrieval_mode,
    )


def _resolve_dependency(request: Request, dependency):
    override = request.app.dependency_overrides.get(dependency)
    if override is not None:
        return override()
    return dependency()
