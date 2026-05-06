from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from zhishu.api.router import api_router
from zhishu.core.config import get_settings
from zhishu.infrastructure.embeddings.openai_provider import EmbeddingConfigurationError
from zhishu.infrastructure.vectorstore.milvus import MilvusConfigurationError


async def _service_unavailable_handler(
    _request: Request,
    exc: EmbeddingConfigurationError | MilvusConfigurationError,
):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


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
    app.add_exception_handler(EmbeddingConfigurationError, _service_unavailable_handler)
    app.add_exception_handler(MilvusConfigurationError, _service_unavailable_handler)
    app.include_router(api_router, prefix="/api")
    return app

app = create_app()
