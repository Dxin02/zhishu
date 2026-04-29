from dataclasses import dataclass, field
from datetime import datetime

from zhishu.core.time import utc_now


@dataclass(slots=True)
class TopicMemory:
    topic_id: str
    core_concepts: list[str] = field(default_factory=list)
    reading_progress: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    stage_summaries: list[str] = field(default_factory=list)
    misconceptions: list[str] = field(default_factory=list)
    user_preferences: list[str] = field(default_factory=list)
    last_updated_at: datetime = field(default_factory=utc_now)
