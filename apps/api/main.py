from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from zhishu.api.router import api_router
from zhishu.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="知枢 API",
        description=(
            "Standalone API for knowledge ingestion, automatic indexing, "
            "grounded retrieval, and space-scoped chat."
        ),
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix="/api")
    return app


app = create_app()
