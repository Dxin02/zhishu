from __future__ import annotations

from dataclasses import dataclass

from zhishu.domain.documents import NormalizedDocument
from zhishu.domain.sources import Source


@dataclass(frozen=True, slots=True)
class ChunkingProfile:
    source_type: str
    parser_family: str
    has_headings: bool
    has_media_blocks: bool
    has_position_metadata: bool


def build_chunking_profile(
    *,
    source: Source,
    document: NormalizedDocument,
    parser_config: dict | None,
) -> ChunkingProfile:
    parser_config = parser_config or {}
    return ChunkingProfile(
        source_type=source.source_type.value,
        parser_family=resolve_parser_family(parser_config),
        has_headings=any(block.block_type == "heading" for block in document.blocks),
        has_media_blocks=any(
            str(block.block_type or "").strip().lower()
            in {"table", "chart", "equation", "image", "figure"}
            for block in document.blocks
        ),
        has_position_metadata=any(
            block.page_no is not None or block.metadata.get("position_int")
            for block in document.blocks
        ),
    )


def normalize_parser_id(value: object) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"naive", "book", "paper"}:
        return normalized
    return ""


def resolve_parser_family(parser_config: dict) -> str:
    parser_id = normalize_parser_id(parser_config.get("parser_id"))
    if parser_id:
        return parser_id
    chunk_method = normalize_parser_id(parser_config.get("chunk_method"))
    if chunk_method in {"book", "paper"}:
        return chunk_method
    return "naive"
