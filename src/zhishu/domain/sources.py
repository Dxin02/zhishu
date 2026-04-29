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
    FETCHED = "fetched"
    PARSED = "parsed"
    NORMALIZED = "normalized"
    CHUNKED = "chunked"
    EMBEDDED = "embedded"
    INDEXED = "indexed"
    COMPLETED = "completed"
    FAILED = "failed"
    WAITING_FALLBACK_CONFIRMATION = "waiting_fallback_confirmation"


@dataclass(slots=True)
class Source:
    source_id: str
    topic_id: str
    source_type: SourceType
    title: str
    uri: str
    status: SourceStatus = SourceStatus.CREATED
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
