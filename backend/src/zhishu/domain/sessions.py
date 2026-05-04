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
    space_id: str
    title: str = ""
    messages: list[ChatMessage] = field(default_factory=list)
    summary: str = ""
    summary_updated_at: datetime | None = None
    last_user_message_at: datetime | None = None
    last_assistant_message_at: datetime | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    @property
    def topic_id(self) -> str:
        # Transitional alias for chat code that is still being moved to `space_id`.
        return self.space_id
