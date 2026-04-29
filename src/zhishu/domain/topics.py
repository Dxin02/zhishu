from dataclasses import dataclass, field
from datetime import datetime

from zhishu.core.time import utc_now


@dataclass(slots=True)
class Topic:
    topic_id: str
    name: str
    description: str = ""
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
