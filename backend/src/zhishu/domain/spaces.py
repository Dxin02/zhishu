from dataclasses import dataclass, field
from datetime import datetime

from zhishu.core.time import utc_now


@dataclass(slots=True)
class Space:
    space_id: str
    name: str
    description: str = ""
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
