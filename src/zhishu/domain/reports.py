from __future__ import annotations

from dataclasses import dataclass, field

from zhishu.core.ids import new_id
from zhishu.core.time import utc_now


@dataclass(slots=True)
class StageReport:
    report_id: str
    topic_id: str
    title: str
    summary: str
    report_type: str = "stage_report"
    key_points: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    source_ids: list[str] = field(default_factory=list)
    citations: list[dict[str, object]] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: utc_now().isoformat())


def new_stage_report_id() -> str:
    return new_id("report")

