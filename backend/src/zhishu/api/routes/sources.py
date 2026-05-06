import json
from pathlib import Path
from typing import Literal

from dataclasses import asdict

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse

from zhishu.api.dependencies import (
    get_embedding_provider,
    get_file_store,
    get_pdf_parser,
    get_vector_store,
)
from zhishu.api.schemas import (
    ChunkResponse,
    DocumentBlockResponse,
    IngestJobResponse,
    SourceImportRequest,
    SourceIndexResponse,
    SourceResponse,
    SourceUpdateRequest,
)
from zhishu.application.ingestion.source_summary import ensure_source_summary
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
from zhishu.domain.sources import Source, SourceType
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
    return [_source_response(source, store=store) for source in store.list_sources(space_id=space_id)]


@router.get("/kbs/{kb_id}/sources", response_model=list[SourceResponse])
async def list_kb_sources(
    kb_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[SourceResponse]:
    kb = store.get_kb(kb_id)
    if kb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KB not found")
    return [_source_response(source, store=store) for source in store.list_sources(kb_id=kb_id)]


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
    return _source_response(source, store=store)


@router.post(
    "/kbs/{kb_id}/sources/upload-pdf",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_pdf_source(
    kb_id: str,
    title: str = Form(...),
    parser_id: Literal["naive", "book", "paper"] = Form(default="naive"),
    file: UploadFile = File(...),
    store: FileStore = Depends(get_file_store),
    pdf_parser=Depends(get_pdf_parser),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    vector_store: MilvusAdapter = Depends(get_vector_store),
) -> SourceResponse:
    kb = store.get_kb(kb_id)
    if kb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KB not found")
    if not title.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Title is required")
    if parser_id not in {"naive", "book", "paper"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid parser_id")
    if not _looks_like_pdf(file):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file must be a PDF")

    upload_path = await _save_uploaded_pdf(store=store, kb_id=kb_id, upload=file)
    try:
        source, _job = run_source_import(
            store=store,
            space_id=kb.space_id,
            kb_id=kb.kb_id,
            source_type=SourceType.PDF,
            title=title.strip(),
            uri=str(upload_path),
            parser_id=parser_id,
            metadata={
                "uploaded_from": "api",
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
    return _source_response(source, store=store)


@router.get("/sources/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: str,
    store: FileStore = Depends(get_file_store),
) -> SourceResponse:
    source = store.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return _source_response(source, store=store)


@router.patch("/sources/{source_id}", response_model=SourceResponse)
async def update_source(
    source_id: str,
    payload: SourceUpdateRequest,
    store: FileStore = Depends(get_file_store),
) -> SourceResponse:
    source = store.update_source(
        source_id=source_id,
        title=payload.title.strip() if isinstance(payload.title, str) else None,
    )
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return _source_response(source, store=store)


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


@router.get("/sources/{source_id}/assets/{asset_ref}")
async def get_source_asset(
    source_id: str,
    asset_ref: str,
    store: FileStore = Depends(get_file_store),
):
    if store.get_source(source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    path = store.get_source_asset_path(source_id, asset_ref)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return FileResponse(path)


def _source_response(source: Source, *, store: FileStore | None = None) -> SourceResponse:
    if store is not None:
        source = ensure_source_summary(store=store, source=source)
    payload = asdict(source)
    payload["source_type"] = source.source_type.value
    payload["status"] = source.status.value
    payload["metadata"] = {
        key: value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        for key, value in payload.get("metadata", {}).items()
    }
    return SourceResponse(**payload)


def _block_response(block: DocumentBlock) -> DocumentBlockResponse:
    return DocumentBlockResponse(**asdict(block))


def _chunk_response(chunk: Chunk) -> ChunkResponse:
    payload = asdict(chunk)
    payload.pop("topic_id", None)
    return ChunkResponse(**payload)


def _looks_like_pdf(upload: UploadFile) -> bool:
    filename = (upload.filename or "").lower()
    content_type = (upload.content_type or "").lower()
    return filename.endswith(".pdf") or content_type == "application/pdf"


async def _save_uploaded_pdf(*, store: FileStore, kb_id: str, upload: UploadFile) -> Path:
    uploads_dir = store.data_dir / "uploads" / kb_id
    uploads_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(upload.filename or "document.pdf").suffix or ".pdf"
    target_path = uploads_dir / f"{SourceType.PDF.value}_{len(list(uploads_dir.glob('*'))):04d}{suffix}"
    target_path.write_bytes(await upload.read())
    await upload.close()
    return target_path
