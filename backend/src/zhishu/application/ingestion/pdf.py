from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

from zhishu.application.ingestion.chunking import build_chunks, materialize_parent_child_chunks
from zhishu.application.ingestion.source_summary import extract_source_summary_metadata
from zhishu.application.ingestion.states import transition_job
from zhishu.core.time import utc_now
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.jobs import IngestJob, IngestParseMode, IngestStage
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore

PdfParser = Callable[[Path], dict[str, Any]]
DEFAULT_PDF_PARSER_CONFIG = {
    "parser_id": "naive",
    "chunk_method": "naive",
    "chunk_token_num": 512,
    "delimiter": "\n",
    "parent_child": {
        "use_parent_child": False,
        "children_delimiter": "\n",
    },
}
PDF_PARSER_CONFIG_OVERRIDES = {
    "naive": {},
    "book": {
        "parser_id": "book",
        "chunk_method": "book",
    },
    "paper": {
        "parser_id": "paper",
        "chunk_method": "paper",
    },
}


def ingest_pdf_file(
    *,
    store: FileStore,
    path: Path,
    source_id: str,
    topic_id: str,
    parser: PdfParser,
    job: IngestJob | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, str] | None = None,
) -> tuple[Source, NormalizedDocument, IngestJob]:
    """PDF 摄入统一适配层。

    这里先不关心底层是 MinerU precise、lightweight 还是本地 fake parser。
    只要 parser 能产出统一的 `markdown_body + blocks + metadata`，知枢就能继续完成：
    - job 状态推进
    - source/document/chunks 落盘
    - 后续检索和引用使用
    """

    ingest_job = job or IngestJob(
        job_id=f"job_{source_id}",
        source_id=source_id,
        kb_id=topic_id,
        space_id="",
    )
    transition_job(ingest_job, IngestStage.PARSING, clear_error=True)
    store.save_job(ingest_job)

    try:
        parsed = parser(Path(path))
    except Exception as exc:
        transition_job(ingest_job, IngestStage.FAILED, last_error=str(exc))
        store.save_job(ingest_job)
        raise

    transition_job(ingest_job, IngestStage.CHUNKING, clear_error=True)
    store.save_job(ingest_job)

    title = str(parsed.get("title") or Path(path).stem).strip() or Path(path).stem
    parse_mode = parsed.get("parse_mode")
    if parse_mode == "precise":
        ingest_job.actual_parse_mode = IngestParseMode.PRECISE
    elif parse_mode == "lightweight":
        ingest_job.actual_parse_mode = IngestParseMode.LIGHTWEIGHT
    ingest_job.selected_provider_key_id = parsed.get("provider_key_id")
    parsed_metadata = dict(parsed.get("metadata", {}))
    if isinstance(metadata, dict) and "parser_id" in metadata:
        parsed_metadata.pop("parser_id", None)
    source = Source(
        source_id=source_id,
        kb_id=topic_id,
        space_id=job.space_id if job is not None else "",
        source_type=SourceType.PDF,
        title=title,
        uri=Path(path).resolve().as_uri(),
        status=SourceStatus.PROCESSING,
        tags=tags or [],
        metadata={**(metadata or {}), **parsed_metadata},
    )
    document = _build_document_from_payload(
        source=source,
        markdown_body=str(parsed["markdown_body"]),
        blocks=parsed.get("blocks", []),
    )
    source.metadata = {
        **source.metadata,
        **extract_source_summary_metadata(document),
    }
    store.save_source(source)
    store.write_document_artifacts(source_id=source_id, document=document)
    store.save_source_assets(
        source_id=source_id,
        assets=dict(parsed.get("assets", {})),
    )
    store.save_job(ingest_job)

    chunks = build_chunks(
        source=source,
        document=document,
        parser_config=_resolve_pdf_parser_config(parsed=parsed, source_metadata=metadata),
    )
    store.save_chunks(source_id, materialize_parent_child_chunks(chunks))
    source.status = SourceStatus.PROCESSING
    store.save_job(ingest_job)
    return source, document, ingest_job


def _build_document_from_payload(
    *,
    source: Source,
    markdown_body: str,
    blocks: list[dict[str, Any]],
) -> NormalizedDocument:
    return NormalizedDocument(
        doc_id=source.source_id,
        source_id=source.source_id,
        title=source.title,
        language="zh",
        markdown_body=markdown_body,
        blocks=[
            _build_block(index=index, payload=payload)
            for index, payload in enumerate(blocks, start=1)
        ],
        metadata={
            **source.metadata,
            "ingested_at": utc_now().isoformat(),
        },
    )


def _build_block(*, index: int, payload: dict[str, Any]) -> DocumentBlock:
    return DocumentBlock(
        block_id=str(payload.get("block_id") or f"b{index:04d}"),
        block_type=str(payload["block_type"]),
        text=str(payload.get("text", "")),
        markdown=str(payload.get("markdown", payload.get("text", ""))),
        page_no=payload.get("page_no"),
        section_path=list(payload.get("section_path", [])),
        asset_refs=list(payload.get("asset_refs", [])),
        metadata=dict(payload.get("metadata", {})),
    )


def _resolve_pdf_parser_config(
    parsed: dict[str, Any],
    source_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    parser_config = parsed.get("parser_config")
    requested_parser_id = _requested_pdf_parser_id(source_metadata)
    parser_id = _resolve_pdf_parser_id(parsed=parsed, parser_config=parser_config, source_metadata=source_metadata)
    resolved = _base_pdf_parser_config(parser_id)

    if isinstance(parser_config, dict):
        resolved.update(parser_config)
        resolved["parser_id"] = parser_id
        if (
            requested_parser_id is not None
            or "parser_id" in parser_config
            or "chunk_method" not in parser_config
        ):
            resolved["chunk_method"] = _base_pdf_parser_config(parser_id)["chunk_method"]
        return resolved

    return resolved


def _resolve_pdf_parser_id(
    *,
    parsed: dict[str, Any],
    parser_config: Any,
    source_metadata: dict[str, Any] | None,
) -> str:
    parsed_parser_id = parsed.get("parser_id")
    parsed_metadata = parsed.get("metadata")
    return _normalize_pdf_parser_id(
        _requested_pdf_parser_id(source_metadata)
        or parsed_parser_id
        or (
            parsed_metadata.get("parser_id")
            if isinstance(parsed_metadata, dict)
            else None
        )
        or (
            parser_config.get("parser_id")
            if isinstance(parser_config, dict)
            else None
        )
        or DEFAULT_PDF_PARSER_CONFIG["parser_id"]
    )


def _requested_pdf_parser_id(source_metadata: dict[str, Any] | None) -> str | None:
    if not isinstance(source_metadata, dict) or "parser_id" not in source_metadata:
        return None
    return _normalize_pdf_parser_id(source_metadata.get("parser_id"))


def _base_pdf_parser_config(parser_id: str) -> dict[str, Any]:
    resolved = copy.deepcopy(DEFAULT_PDF_PARSER_CONFIG)
    resolved.update(PDF_PARSER_CONFIG_OVERRIDES.get(parser_id, {}))
    resolved["parser_id"] = parser_id
    return resolved


def _normalize_pdf_parser_id(value: Any) -> str:
    parser_id = str(value or DEFAULT_PDF_PARSER_CONFIG["parser_id"]).strip().lower()
    if parser_id in PDF_PARSER_CONFIG_OVERRIDES:
        return parser_id
    return DEFAULT_PDF_PARSER_CONFIG["parser_id"]
