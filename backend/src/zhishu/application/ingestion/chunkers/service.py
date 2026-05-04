from __future__ import annotations

from zhishu.application.ingestion.chunkers.profile import build_chunking_profile
from zhishu.application.ingestion.chunkers.selector import select_chunking_strategy
from zhishu.application.ingestion.chunkers.strategies.common import (
    extract_line_records,
    extract_media_blocks,
    materialize_record_groups,
    renumber_chunks,
)
from zhishu.application.ingestion.chunkers.strategies.hierarchical import (
    build_book_record_groups,
)
from zhishu.application.ingestion.chunkers.strategies.linear import build_linear_record_groups
from zhishu.application.ingestion.chunkers.strategies.media import build_media_chunks
from zhishu.application.ingestion.chunkers.strategies.paper import build_paper_record_groups
from zhishu.application.ingestion.chunkers.strategies.structured_text import (
    build_structured_text_chunks,
)
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import NormalizedDocument
from zhishu.domain.sources import Source


def build_document_chunks(
    *,
    source: Source,
    document: NormalizedDocument,
    max_chars: int = 800,
    parser_config: dict | None = None,
) -> list[Chunk]:
    parser_config = parser_config or {}
    profile = build_chunking_profile(
        source=source,
        document=document,
        parser_config=parser_config,
    )
    strategy = select_chunking_strategy(profile)

    if strategy.name == "structured_text":
        return build_structured_text_chunks(
            source=source,
            document=document,
            max_chars=max_chars,
            chunker_name=strategy.chunker_name,
        )

    line_records = extract_line_records(document)
    media_blocks = extract_media_blocks(document)
    if strategy.name == "hierarchical":
        groups = build_book_record_groups(line_records=line_records)
    elif strategy.name == "paper":
        groups = build_paper_record_groups(line_records=line_records)
    else:
        groups = build_linear_record_groups(
            line_records=line_records,
            parser_config=parser_config,
            max_chars=max_chars,
        )

    text_chunks = materialize_record_groups(
        source=source,
        groups=groups,
        child_delimiter=parser_config.get("children_delimiter", ""),
        parser_config=parser_config,
        chunker_name=strategy.chunker_name,
        split_children=strategy.split_children,
    )
    media_chunks = build_media_chunks(source=source, blocks=media_blocks)
    return renumber_chunks(source=source, chunks=[*text_chunks, *media_chunks])
