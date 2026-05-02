from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Response, status

from zhishu.api.dependencies import get_embedding_provider, get_file_store, get_vector_store
from zhishu.api.schemas import (
    ChunkResponse,
    DocumentBlockResponse,
    IngestJobResponse,
    SourceImportRequest,
    SourceIndexResponse,
    SourceResponse,
)
from zhishu.application.ingestion.source_import import (
    import_source as run_source_import,
)
from zhishu.application.ingestion.source_import import (
    retry_source_import,
)
from zhishu.application.retrieval.indexing import index_source_chunks
from zhishu.core.errors import NotFoundError, ZhishuError
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock
from zhishu.domain.sources import Source
from zhishu.infrastructure.embeddings.openai_provider import (
    EmbeddingConfigurationError,
    EmbeddingProvider,
)
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import MilvusAdapter, MilvusConfigurationError

router = APIRouter(tags=["sources"])


@router.get("/spaces/{space_id}/sources", response_model=list[SourceResponse])
async def list_space_sources(
    space_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[SourceResponse]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    return [_source_response(source) for source in store.list_sources(space_id=space_id)]


@router.get("/kbs/{kb_id}/sources", response_model=list[SourceResponse])
async def list_kb_sources(
    kb_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[SourceResponse]:
    kb = store.get_kb(kb_id)
    if kb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KB not found")
    return [_source_response(source) for source in store.list_sources(kb_id=kb_id)]


@router.post("/kbs/{kb_id}/sources/import", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def import_source(
    kb_id: str,
    payload: SourceImportRequest,
    store: FileStore = Depends(get_file_store),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    vector_store: MilvusAdapter = Depends(get_vector_store),
) -> SourceResponse:
    kb = store.get_kb(kb_id)
    if kb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KB not found")
    if payload.source_type.value in {"markdown", "web"} and (
        not payload.content or not payload.content.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source content is required",
        )

    try:
        source, _job = run_source_import(
            store=store,
            space_id=kb.space_id,
            kb_id=kb.kb_id,
            source_type=payload.source_type,
            title=payload.title,
            uri=payload.uri,
            content=payload.content,
            parser_id=payload.parser_id,
            tags=payload.tags,
            metadata=payload.metadata,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return _source_response(source)


@router.get("/sources/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> SourceResponse:
    source = store.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return _source_response(source)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> Response:
    if not store.delete_source(source_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sources/{source_id}/index", response_model=SourceIndexResponse)
async def index_source(
    source_id: str,
    store: FileStore = Depends(get_file_store),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    vector_store: MilvusAdapter = Depends(get_vector_store),
) -> SourceIndexResponse:
    """把已 chunk 的 source 建入向量库。

    真实线上链路后续会由 ingest job 自动调用；第一版先暴露手动 API，方便前端和调试台
    明确看到“解析完成 -> 切片完成 -> 建索引”的边界。
    """

    try:
        result = index_source_chunks(
            store=store,
            source_id=source_id,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (EmbeddingConfigurationError, MilvusConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ZhishuError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SourceIndexResponse(
        source_id=result.source_id,
        kb_id=result.kb_id,
        indexed_chunk_count=result.indexed_chunk_count,
        collection_name=result.collection_name,
    )


@router.post("/sources/{source_id}/retry", response_model=IngestJobResponse)
async def retry_source(
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> IngestJobResponse:
    try:
        _source, job = retry_source_import(store=store, source_id=source_id)
    except ValueError as exc:
        message = str(exc)
        if message == "Source not found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message) from exc
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    from zhishu.api.routes.jobs import _job_response

    return _job_response(job)


@router.get("/sources/{source_id}/blocks", response_model=list[DocumentBlockResponse])
async def get_source_blocks(
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[DocumentBlockResponse]:
    if store.get_source(source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return [_block_response(block) for block in store.get_blocks(source_id)]


@router.get("/sources/{source_id}/chunks", response_model=list[ChunkResponse])
async def get_source_chunks(
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[ChunkResponse]:
    if store.get_source(source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return [_chunk_response(chunk) for chunk in store.get_chunks(source_id)]


def _source_response(source: Source) -> SourceResponse:
    payload = asdict(source)
    payload["source_type"] = source.source_type.value
    payload["status"] = source.status.value
    return SourceResponse(**payload)


def _block_response(block: DocumentBlock) -> DocumentBlockResponse:
    return DocumentBlockResponse(**asdict(block))


def _chunk_response(chunk: Chunk) -> ChunkResponse:
    payload = asdict(chunk)
    payload.pop("topic_id", None)
    return ChunkResponse(**payload)
