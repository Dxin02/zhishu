from __future__ import annotations

from zhishu.application.ingestion.chunkers.strategies.common import citation_anchor
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source


def build_structured_text_chunks(
    *,
    source: Source,
    document: NormalizedDocument,
    max_chars: int,
    chunker_name: str,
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
                kb_id=source.kb_id,
                space_id=source.space_id,
                block_ids=[block.block_id for block in current_blocks],
                text=text,
                title=source.title,
                section_path=list(current_section_path),
                page_no=current_page_no,
                tags=list(source.tags),
                citation_anchor=citation_anchor(first_block),
                metadata={
                    "source_type": source.source_type.value,
                    "chunker": chunker_name,
                },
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
