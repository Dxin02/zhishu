from __future__ import annotations

import json

from zhishu.application.ingestion.chunkers.strategies.common import (
    citation_anchor,
    collect_positions,
    fine_grained_tokens,
    media_display_text,
    page_numbers,
    tokenize_text,
)
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock
from zhishu.domain.sources import Source


def build_media_chunks(*, source: Source, blocks: list[DocumentBlock]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for block in blocks:
        text = media_display_text(block)
        if not text:
            continue
        positions = collect_positions([block])
        doc_type = "table" if block.block_type == "table" else "image"
        tokens = tokenize_text(text)
        metadata = {
            "source_type": source.source_type.value,
            "chunker": "zhishu-pdf-media",
            "doc_type": doc_type,
            "doc_type_kwd": doc_type,
            "path_text": " > ".join(block.section_path).strip(),
            "content_with_weight": text,
            "content_ltks": " ".join(tokens),
            "content_sm_ltks": " ".join(fine_grained_tokens(tokens)),
            "position_int": json.dumps(positions, ensure_ascii=False),
            "page_num_int": json.dumps(page_numbers(positions), ensure_ascii=False),
            "top_int": json.dumps([position[3] for position in positions], ensure_ascii=False),
            "layout_types": [str(block.metadata.get("layout_type", "") or block.block_type)],
            "media_block_type": block.block_type,
            "asset_refs": list(block.asset_refs),
        }
        if block.block_type == "table":
            metadata["table_html"] = str(
                block.metadata.get("table_html")
                or block.metadata.get("html")
                or block.metadata.get("table_body")
                or ""
            )
            metadata["table_body"] = str(block.metadata.get("table_body", "") or "")
            metadata["table_caption"] = list(block.metadata.get("table_caption", []) or [])
            metadata["table_footnote"] = list(block.metadata.get("table_footnote", []) or [])
        if block.block_type in {"figure", "image"}:
            metadata["figure_kind"] = str(block.metadata.get("figure_kind", "") or "visual")
        if block.block_type == "chart":
            metadata["chart_content"] = text
        if block.block_type == "equation":
            metadata["equation_text"] = text
        chunks.append(
            Chunk(
                chunk_id="",
                source_id=source.source_id,
                kb_id=source.kb_id,
                space_id=source.space_id,
                text=text,
                title=source.title,
                section_path=list(block.section_path),
                block_ids=[block.block_id],
                page_no=block.page_no,
                tags=list(source.tags),
                citation_anchor=citation_anchor(block),
                available_int=1,
                mom_id="",
                metadata=metadata,
            )
        )
    return chunks
