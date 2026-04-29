from dataclasses import dataclass, field
from datetime import datetime

from zhishu.core.time import utc_now


@dataclass(slots=True)
class ChatMessage:
    role: str
    content: str
    created_at: datetime = field(default_factory=utc_now)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class ChatSession:
    session_id: str
    topic_id: str
    title: str = ""
    messages: list[ChatMessage] = field(default_factory=list)
    summary: str = ""
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
