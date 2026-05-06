from fastapi import APIRouter

from zhishu.api.dependencies import get_embedding_runtime_status, get_retrieval_runtime_status
from zhishu.api.routes import chat, jobs, kbs, retrieval, sources, spaces, workspace

api_router = APIRouter()
api_router.include_router(spaces.router)
api_router.include_router(kbs.router)
api_router.include_router(sources.router)
api_router.include_router(jobs.router)
api_router.include_router(retrieval.router)
api_router.include_router(chat.router)
api_router.include_router(workspace.router)


@api_router.get("/health")
async def health() -> dict[str, str]:
    embedding = get_embedding_runtime_status()
    retrieval = get_retrieval_runtime_status()
    status = "ok" if embedding["available"] != "false" else "degraded"
    return {
        "status": status,
        "service": "zhishu",
        "embedding_route": embedding["route"],
        "embedding_provider": embedding["provider"],
        "embedding_model": embedding["model"],
        "embedding_supports_multimodal": embedding["supports_multimodal"],
        "embedding_available": embedding["available"],
        "embedding_configured_device": embedding["configured_device"],
        "embedding_detail": embedding["detail"],
        "query_enhancer_mode": retrieval["query_enhancer_mode"],
        "reranker_mode": retrieval["reranker_mode"],
    }
