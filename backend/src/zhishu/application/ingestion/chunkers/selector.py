from __future__ import annotations

from dataclasses import dataclass

from zhishu.application.ingestion.chunkers.profile import ChunkingProfile


@dataclass(frozen=True, slots=True)
class ChunkingStrategySpec:
    name: str
    chunker_name: str
    split_children: bool


def select_chunking_strategy(profile: ChunkingProfile) -> ChunkingStrategySpec:
    if profile.source_type != "pdf":
        return ChunkingStrategySpec(
            name="structured_text",
            chunker_name="zhishu-structured-text",
            split_children=False,
        )
    if profile.parser_family == "book":
        return ChunkingStrategySpec(
            name="hierarchical",
            chunker_name="zhishu-pdf-book",
            split_children=False,
        )
    if profile.parser_family == "paper":
        return ChunkingStrategySpec(
            name="paper",
            chunker_name="zhishu-pdf-paper",
            split_children=False,
        )
    return ChunkingStrategySpec(
        name="linear",
        chunker_name="zhishu-pdf-naive",
        split_children=True,
    )
