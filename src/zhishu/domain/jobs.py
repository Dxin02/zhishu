from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class IngestStage(StrEnum):
    CREATED = "created"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"


class IngestParseMode(StrEnum):
    PRECISE_PREFERRED = "precise_preferred"
    PRECISE = "precise"
    LIGHTWEIGHT = "lightweight"


@dataclass(slots=True)
class IngestJobAttempt:
    provider_key_id: str
    parse_mode: IngestParseMode
    outcome: str
    error_code: str | int | None = None
    error_message: str | None = None


@dataclass(slots=True)
class IngestJob:
    """资料摄入任务记录。

    Source 负责描述“这份资料是什么”，IngestJob 负责描述“这份资料处理到哪一步了”。
    两者分开后，失败重试、状态恢复和任务列表才能稳定实现。
    """

    job_id: str
    source_id: str
    kb_id: str
    space_id: str
    stage: IngestStage = IngestStage.CREATED
    last_error: str | None = None
    requested_parse_mode: IngestParseMode = IngestParseMode.PRECISE_PREFERRED
    actual_parse_mode: IngestParseMode | None = None
    selected_provider_key_id: str | None = None
    provider_attempts: list[IngestJobAttempt] = field(default_factory=list)
    fallback_required: bool = False
    fallback_reason: str | None = None
    quota_snapshot: dict[str, Any] = field(default_factory=dict)

    @property
    def is_resumable(self) -> bool:
        return self.stage != IngestStage.COMPLETED

    @property
    def topic_id(self) -> str:
        # Transitional alias for code paths not yet migrated to `space_id`.
        return self.space_id
