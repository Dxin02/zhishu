from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Chunk:
    chunk_id: str
    source_id: str
    text: str
    title: str
    kb_id: str = ""
    space_id: str = ""
    topic_id: str = ""
    section_path: list[str] = field(default_factory=list)
    block_ids: list[str] = field(default_factory=list)
    page_no: int | None = None
    tags: list[str] = field(default_factory=list)
    citation_anchor: str = ""
    available_int: int = 1
    mom_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.kb_id:
            self.kb_id = self.topic_id
        if not self.topic_id:
            self.topic_id = self.kb_id
