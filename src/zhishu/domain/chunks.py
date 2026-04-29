from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Chunk:
    chunk_id: str
    source_id: str
    topic_id: str
    text: str
    title: str
    section_path: list[str] = field(default_factory=list)
    block_ids: list[str] = field(default_factory=list)
    page_no: int | None = None
    tags: list[str] = field(default_factory=list)
    citation_anchor: str = ""
    available_int: int = 1
    mom_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
