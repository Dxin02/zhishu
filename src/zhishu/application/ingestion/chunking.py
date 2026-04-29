from __future__ import annotations

import copy

from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source
from zhishu.application.ingestion.ragflow_chunking import build_pdf_chunks


def build_chunks(
    *,
    source: Source,
    document: NormalizedDocument,
    max_chars: int = 800,
    parser_config: dict | None = None,
) -> list[Chunk]:
    parser_config = parser_config or {}
    if source.source_type.value == "pdf":
        return build_pdf_chunks(
            source=source,
            document=document,
            max_chars=max_chars,
            parser_config=parser_config,
        )
    return _build_section_chunks(source=source, document=document, max_chars=max_chars)


def _build_section_chunks(
    *,
    source: Source,
    document: NormalizedDocument,
    max_chars: int,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    current_blocks: list[DocumentBlock] = []
    current_text_parts: list[str] = []
    current_section_path: list[str] = []
    current_page_no: int | None = None

    def flush() -> None:
        nonlocal current_blocks, current_text_parts, current_section_path, current_page_no
        if not current_blocks:
            return
        text = "\n\n".join(part for part in current_text_parts if part.strip()).strip()
        if not text:
            current_blocks = []
            current_text_parts = []
            current_section_path = []
            current_page_no = None
            return
        first_block = current_blocks[0]
        chunks.append(
            Chunk(
                chunk_id=f"chunk_{source.source_id}_{len(chunks) + 1:03d}",
                source_id=source.source_id,
                topic_id=source.topic_id,
                block_ids=[block.block_id for block in current_blocks],
                text=text,
                title=source.title,
                section_path=list(current_section_path),
                page_no=current_page_no,
                tags=list(source.tags),
                citation_anchor=_citation_anchor(first_block),
                metadata={"source_type": source.source_type.value},
            )
        )
        current_blocks = []
        current_text_parts = []
        current_section_path = []
        current_page_no = None

    for block in document.blocks:
        block_text = block.text.strip()
        if not block_text:
            continue
        if block.block_type == "heading":
            # 标题只进入 section_path，不直接做检索文本；否则标题会被重复写进多个 chunk。
            flush()
            continue

        section_path = block.section_path or []
        prefix = " > ".join(section_path).strip()
        candidate_text = f"{prefix}\n\n{block_text}" if prefix else block_text
        same_section = current_section_path == section_path
        current_length = len("\n\n".join(current_text_parts))

        if current_blocks and (
            (not same_section) or (current_length + len(candidate_text) > max_chars)
        ):
            flush()

        if not current_blocks:
            current_section_path = list(section_path)
            current_page_no = block.page_no

        current_blocks.append(block)
        current_text_parts.append(candidate_text)

    flush()
    return chunks


def materialize_parent_child_chunks(chunks: list[Chunk]) -> list[Chunk]:
    materialized: list[Chunk] = []
    parent_ids: set[str] = set()

    for chunk in chunks:
        child = copy.deepcopy(chunk)
        child.available_int = int(child.available_int or 1)
        parent_text = str(child.metadata.get("mom_with_weight", "") or "")
        mom_id = str(child.mom_id or child.metadata.get("mom_id", "") or "")
        if parent_text and mom_id:
            child.mom_id = mom_id
            if mom_id not in parent_ids:
                parent_ids.add(mom_id)
                materialized.append(
                    Chunk(
                        chunk_id=mom_id,
                        source_id=child.source_id,
                        topic_id=child.topic_id,
                        text=parent_text,
                        title=child.title,
                        section_path=list(child.section_path),
                        block_ids=list(child.block_ids),
                        page_no=child.page_no,
                        tags=list(child.tags),
                        citation_anchor=child.citation_anchor,
                        available_int=0,
                        mom_id="",
                        metadata={
                            "source_type": child.metadata.get("source_type", ""),
                            "chunker": child.metadata.get("chunker", ""),
                            "doc_type": child.metadata.get("doc_type", "text"),
                            "doc_type_kwd": child.metadata.get("doc_type_kwd", "text"),
                            "path_text": child.metadata.get("path_text", ""),
                            "content_with_weight": parent_text,
                            "position_int": child.metadata.get("position_int", "[]"),
                            "page_num_int": child.metadata.get("page_num_int", "[]"),
                            "top_int": child.metadata.get("top_int", "[]"),
                        },
                    )
                )
        materialized.append(child)

    return materialized

def _citation_anchor(block: DocumentBlock) -> str:
    if block.page_no is not None:
        return f"p{block.page_no}#{block.block_id}"
    return block.block_id
