from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from zhishu.domain.sources import SourceType


class SpaceCreateRequest(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""


class SpaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    description: str | None = None


class KBResponse(BaseModel):
    kb_id: str
    space_id: str
    name: str
    description: str
    is_default: bool
    created_at: datetime
    updated_at: datetime


class SpaceResponse(BaseModel):
    space_id: str
    name: str
    description: str
    created_at: datetime
    updated_at: datetime
    default_kb: KBResponse | None = None


class SourceResponse(BaseModel):
    source_id: str
    space_id: str
    kb_id: str
    source_type: str
    title: str
    uri: str
    status: str
    tags: list[str]
    metadata: dict[str, str]
    created_at: datetime
    updated_at: datetime


class SourceImportRequest(BaseModel):
    source_type: SourceType
    title: str = Field(min_length=1)
    uri: str | None = None
    content: str | None = None
    parser_id: Literal["naive", "book", "paper"] = "naive"
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)


class SourceUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1)


class DocumentBlockResponse(BaseModel):
    block_id: str
    block_type: str
    text: str
    markdown: str
    page_no: int | None
    section_path: list[str]
    asset_refs: list[str]
    metadata: dict[str, object] = Field(default_factory=dict)


class ChunkResponse(BaseModel):
    chunk_id: str
    source_id: str
    kb_id: str
    space_id: str
    text: str
    title: str
    section_path: list[str]
    block_ids: list[str]
    page_no: int | None
    tags: list[str]
    citation_anchor: str
    available_int: int
    mom_id: str
    metadata: dict[str, object]


class SourceIndexResponse(BaseModel):
    source_id: str
    kb_id: str
    indexed_chunk_count: int
    collection_name: str


class RetrievePreviewRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=20)
    kb_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    retrieval_mode: Literal["lexical", "milvus", "auto"] = "milvus"


class IngestJobAttemptResponse(BaseModel):
    provider_key_id: str
    parse_mode: str
    outcome: str
    error_code: str | int | None
    error_message: str | None


class IngestJobResponse(BaseModel):
    job_id: str
    source_id: str
    space_id: str
    kb_id: str
    stage: str
    last_error: str | None
    requested_parse_mode: str
    actual_parse_mode: str | None
    selected_provider_key_id: str | None
    provider_attempts: list[IngestJobAttemptResponse]
    fallback_required: bool
    fallback_reason: str | None
    quota_snapshot: dict[str, object]
    is_resumable: bool


class IngestJobRetryResponse(IngestJobResponse):
    pass


class ChatRequest(BaseModel):
    query: str = Field(min_length=1)
    session_id: str | None = None
    top_k: int = Field(default=8, ge=1, le=20)
    kb_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    retrieval_mode: Literal["lexical", "milvus", "auto"] = "milvus"


class DirectChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class DirectChatRequest(BaseModel):
    query: str = Field(min_length=1)
    history: list[DirectChatHistoryItem] = Field(default_factory=list)


class ChatMessageResponse(BaseModel):
    role: str
    content: str
    created_at: datetime
    metadata: dict[str, str] = Field(default_factory=dict)


class ChatSessionResponse(BaseModel):
    session_id: str
    space_id: str
    title: str = ""
    summary: str = ""
    created_at: datetime
    updated_at: datetime


class ChatSessionDetailResponse(ChatSessionResponse):
    messages: list[ChatMessageResponse] = Field(default_factory=list)


class ChatSessionUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1)


class WorkspaceOverviewResponse(BaseModel):
    space: SpaceResponse
    sources: list[SourceResponse] = Field(default_factory=list)
    sessions: list[ChatSessionResponse] = Field(default_factory=list)


class WorkspacePdfUploadItemResponse(BaseModel):
    filename: str
    title: str
    source_id: str | None = None
    error: str | None = None


class WorkspacePdfUploadResponse(WorkspaceOverviewResponse):
    parser_id: Literal["naive", "book", "paper"]
    uploaded: list[WorkspacePdfUploadItemResponse] = Field(default_factory=list)
    failed: list[WorkspacePdfUploadItemResponse] = Field(default_factory=list)


class WorkspaceSourceDetailResponse(BaseModel):
    space: SpaceResponse
    source: SourceResponse
    chunks: list[ChunkResponse] = Field(default_factory=list)


class WorkspaceChatRequest(BaseModel):
    query: str = Field(min_length=1)
    session_id: str | None = None
    top_k: int = Field(default=8, ge=1, le=20)
    retrieval_mode: Literal["lexical", "milvus", "auto"] = "milvus"


class WorkspaceRetrievePreviewRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=20)
    retrieval_mode: Literal["lexical", "milvus", "auto"] = "milvus"


class MemoryRefreshRequest(BaseModel):
    source_ids: list[str] = Field(default_factory=list)
    max_chunks: int = Field(default=8, ge=1, le=50)


class ReportGenerateRequest(BaseModel):
    source_ids: list[str] = Field(default_factory=list)
    max_chunks: int = Field(default=8, ge=1, le=50)
