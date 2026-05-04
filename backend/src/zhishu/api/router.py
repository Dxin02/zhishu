from fastapi import APIRouter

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
    return {"status": "ok", "service": "zhishu"}
