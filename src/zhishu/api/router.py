from fastapi import APIRouter

from zhishu.api.routes import jobs, retrieval, sources, topic_services, topics

api_router = APIRouter()
api_router.include_router(topics.router)
api_router.include_router(sources.router)
api_router.include_router(retrieval.router)
api_router.include_router(jobs.router)
api_router.include_router(topic_services.router)


@api_router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "zhishu"}
