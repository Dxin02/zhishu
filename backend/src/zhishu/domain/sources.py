from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from zhishu.core.time import utc_now


class SourceType(StrEnum):
    MARKDOWN = "markdown"
    PDF = "pdf"
    WEB = "web"


class SourceStatus(StrEnum):
    CREATED = "created"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


@dataclass(slots=True)
class Source:
    source_id: str
    kb_id: str
    space_id: str
    source_type: SourceType
    title: str
    uri: str
    status: SourceStatus = SourceStatus.CREATED
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    @property
    def topic_id(self) -> str:
        # Transitional alias for retrieval/chunking code that still uses the old field name
        # while the external API moves to `space/kb`.
        return self.kb_id
