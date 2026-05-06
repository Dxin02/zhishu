from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlparse

from zhishu.application.ingestion.chunking import build_chunks
from zhishu.application.ingestion.markdown import normalize_markdown
from zhishu.application.ingestion.pdf import ingest_pdf_file
from zhishu.application.ingestion.source_summary import extract_source_summary_metadata
from zhishu.application.ingestion.states import (
    IngestResumeAction,
    resume_action_for_stage,
    transition_job,
)
from zhishu.application.ingestion.web import normalize_web_html
from zhishu.core.config import Settings
from zhishu.core.ids import new_id
from zhishu.domain.jobs import IngestJob, IngestParseMode, IngestStage
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.mineru.client import (
    build_local_mineru_service_parser_from_env,
    build_mineru_parser_from_env,
)
from zhishu.infrastructure.storage.file_store import FileStore


def import_source(
    *,
    store: FileStore,
    space_id: str,
    kb_id: str,
    source_type: SourceType,
    title: str,
    uri: str | None = None,
    content: str | None = None,
    parser_id: Literal["naive", "book", "paper"] = "naive",
    tags: list[str] | None = None,
    metadata: dict[str, str] | None = None,
    pdf_parser: Any | None = None,
    embedding_provider: Any | None = None,
    vector_store: Any | None = None,
) -> tuple[Source, IngestJob]:
    source_id = new_id("src")
    source = Source(
        source_id=source_id,
        kb_id=kb_id,
        space_id=space_id,
        source_type=source_type,
        title=title,
        uri=_default_uri(source_id=source_id, source_type=source_type, uri=uri),
        status=SourceStatus.CREATED,
        tags=tags or [],
        metadata=_build_source_metadata(
            source_type=source_type,
            metadata=metadata,
            parser_id=parser_id,
        ),
    )
    job = IngestJob(
        job_id=new_id("job"),
        source_id=source_id,
        kb_id=kb_id,
        space_id=space_id,
        requested_parse_mode=IngestParseMode.PRECISE_PREFERRED,
    )
    store.save_source(source)
    store.save_job(job)
    source, job = _run_import(
        store=store,
        source=source,
        job=job,
        content=content,
        pdf_parser=pdf_parser,
    )
    if embedding_provider is not None and vector_store is not None:
        source, job = _auto_index_source(
            store=store,
            source=source,
            job=job,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
        )
    elif job.stage == IngestStage.CHUNKING:
        source.status = SourceStatus.PROCESSING
        store.save_source(source)
    return source, job


def retry_source_import(
    *,
    store: FileStore,
    source_id: str,
    pdf_parser: Any | None = None,
) -> tuple[Source, IngestJob]:
    source = store.get_source(source_id)
    if source is None:
        raise ValueError("Source not found")
    jobs = store.list_jobs(source_id=source_id)
    if not jobs:
        raise ValueError("Source has no ingest job")
    job = jobs[-1]
    action = resume_action_for_stage(job.stage)
    if action != IngestResumeAction.RERUN_FROM_SOURCE:
        raise ValueError(f"Source not resumable from stage '{job.stage.value}'")

    # 状态恢复只允许从 source 真相源重新跑，避免半路复用旧中间产物造成 source/job 不一致。
    transition_job(job, IngestStage.PARSING, clear_error=True)
    store.save_job(job)
    return _run_import(
        store=store,
        source=source,
        job=job,
        content=_load_retry_content(store=store, source=source),
        pdf_parser=pdf_parser,
    )


def _run_import(
    *,
    store: FileStore,
    source: Source,
    job: IngestJob,
    content: str | None,
    pdf_parser: Any | None,
) -> tuple[Source, IngestJob]:
    try:
        if source.source_type == SourceType.MARKDOWN:
            normalized_source, normalized_job = _import_markdown_or_web(
                store=store,
                source=source,
                job=job,
                content=content,
                source_type=SourceType.MARKDOWN,
            )
        elif source.source_type == SourceType.WEB:
            normalized_source, normalized_job = _import_markdown_or_web(
                store=store,
                source=source,
                job=job,
                content=content,
                source_type=SourceType.WEB,
            )
        elif source.source_type == SourceType.PDF:
            normalized_source, _document, normalized_job = ingest_pdf_file(
                store=store,
                path=_source_path(source.uri),
                source_id=source.source_id,
                topic_id=source.kb_id,
                parser=pdf_parser or build_pdf_parser_from_env(),
                job=job,
                tags=source.tags,
                metadata=source.metadata,
            )
        else:
            raise ValueError(f"Unsupported source type '{source.source_type.value}'")
    except Exception as exc:
        source.status = SourceStatus.FAILED
        store.save_source(source)
        if job.stage != IngestStage.FAILED:
            transition_job(job, IngestStage.FAILED, last_error=str(exc))
        else:
            job.last_error = str(exc)
        store.save_job(job)
        raise
    return normalized_source, normalized_job


def build_pdf_parser_from_env():
    settings = Settings()
    backend = settings.pdf_parser_backend.strip().lower()
    if backend == "mineru_local_service":
        return build_local_mineru_service_parser_from_env(
            {
                "ZHISHU_MINERU_LOCAL_SERVICE_URL": settings.mineru_local_service_url,
                "ZHISHU_MINERU_LOCAL_BACKEND": settings.mineru_local_backend,
                "ZHISHU_MINERU_LOCAL_LANG_LIST": settings.mineru_local_lang_list,
            }
        )
    if backend == "mineru_cloud_api":
        return build_mineru_parser_from_env(
            {
                "ZHISHU_MINERU_API_BASE_URL": settings.mineru_api_base_url,
                "ZHISHU_MINERU_API_TOKEN": settings.mineru_api_token,
                "ZHISHU_MINERU_FORCE_LIGHTWEIGHT": settings.mineru_force_lightweight,
            }
        )
    raise RuntimeError(f"Unsupported ZHISHU_PDF_PARSER_BACKEND '{backend}'")


def _import_markdown_or_web(
    *,
    store: FileStore,
    source: Source,
    job: IngestJob,
    content: str | None,
    source_type: SourceType,
) -> tuple[Source, IngestJob]:
    if not content or not content.strip():
        raise ValueError("Source content is required")

    if job.stage == IngestStage.CREATED:
        transition_job(job, IngestStage.PARSING, clear_error=True)
        store.save_job(job)

    if source_type == SourceType.MARKDOWN:
        document = normalize_markdown(source=source, content=content)
    else:
        document = normalize_web_html(source=source, html_body=content)
    transition_job(job, IngestStage.CHUNKING, clear_error=True)
    store.save_job(job)
    # 统一把 parser / site_name / parse_path 等规范化元信息回写到 source，
    # 这样 source 列表和 job 调试不必再反查 document 才知道这份资料是怎么进来的。
    source.metadata = {
        **source.metadata,
        **document.metadata,
        **extract_source_summary_metadata(document),
    }
    chunks = build_chunks(source=source, document=document)
    store.write_document_artifacts(source_id=source.source_id, document=document)
    store.save_chunks(source.source_id, chunks)
    source.status = SourceStatus.PROCESSING
    store.save_source(source)
    store.save_job(job)
    return source, job


def _auto_index_source(
    *,
    store: FileStore,
    source: Source,
    job: IngestJob,
    embedding_provider: Any,
    vector_store: Any,
) -> tuple[Source, IngestJob]:
    from zhishu.application.retrieval.indexing import index_source_chunks

    transition_job(job, IngestStage.EMBEDDING, clear_error=True)
    store.save_job(job)
    transition_job(job, IngestStage.INDEXING, clear_error=True)
    store.save_job(job)
    index_source_chunks(
        store=store,
        source_id=source.source_id,
        embedding_provider=embedding_provider,
        vector_store=vector_store,
    )
    source = store.get_source(source.source_id) or source
    transition_job(job, IngestStage.COMPLETED, clear_error=True)
    store.save_job(job)
    return source, job


def _load_retry_content(*, store: FileStore, source: Source) -> str | None:
    if source.source_type == SourceType.PDF:
        return None
    source_dir = store.sources_dir / source.source_id
    document_path = source_dir / "document.md"
    # markdown/web 第一版没有单独保存原始抓取 payload，这里退回到已落盘 document 重新执行。
    # 这意味着恢复边界是“从规范化后的可读文本重跑”，不是回放最初 HTTP/粘贴输入。
    if not document_path.exists():
        raise ValueError("Source content is not recoverable for retry")
    return document_path.read_text(encoding="utf-8")


def _default_uri(*, source_id: str, source_type: SourceType, uri: str | None) -> str:
    if uri:
        return uri
    if source_type == SourceType.PDF:
        raise ValueError("PDF source uri is required")
    return f"memory://{source_id}.md"


def _build_source_metadata(
    *,
    source_type: SourceType,
    metadata: dict[str, str] | None,
    parser_id: Literal["naive", "book", "paper"],
) -> dict[str, str]:
    if source_type != SourceType.PDF:
        return metadata or {}
    return {**(metadata or {}), "parser_id": parser_id}


def _source_path(uri: str) -> Path:
    if uri.startswith("file://"):
        parsed = urlparse(uri)
        return Path(unquote(parsed.path))
    return Path(uri)
