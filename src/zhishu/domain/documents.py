from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class DocumentBlock:
    block_id: str
    block_type: str
    text: str
    markdown: str = ""
    page_no: int | None = None
    section_path: list[str] = field(default_factory=list)
    asset_refs: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class NormalizedDocument:
    doc_id: str
    source_id: str
    title: str
    language: str
    markdown_body: str
    blocks: list[DocumentBlock]
    metadata: dict[str, str] = field(default_factory=dict)
