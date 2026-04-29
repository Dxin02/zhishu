from __future__ import annotations

import json
import re
from typing import Any

from zhishu.application.memory.topic_memory import get_topic_memory
from zhishu.domain.reports import StageReport, new_stage_report_id
from zhishu.infrastructure.storage.file_store import FileStore


def list_stage_reports(*, store: FileStore, topic_id: str) -> list[StageReport]:
    return store.list_stage_reports(topic_id)


async def generate_stage_report(
    *,
    store: FileStore,
    topic_id: str,
    agent_loop: Any,
    source_ids: list[str] | None = None,
    max_chunks: int = 8,
) -> StageReport:
    """生成 topic 阶段报告。

    报告使用 topic memory + chunk citations 共同生成。citation 必须保留，
    因为这是后续面试里解释“回答依据充分性”和“阶段总结可信度”的关键证据。
    """

    memory = get_topic_memory(store=store, topic_id=topic_id)
    citations, used_source_ids = _report_chunk_rows(
        store=store,
        topic_id=topic_id,
        source_ids=source_ids,
        max_chunks=max_chunks,
    )
    if not citations:
        report = StageReport(
            report_id=new_stage_report_id(),
            topic_id=topic_id,
            title="No Indexed Materials Yet",
            summary="There are no indexed chunks available for this topic yet.",
            open_questions=memory.open_questions,
        )
        store.append_stage_report(report)
        return report

    response = await agent_loop.process_direct(
        content=_build_report_prompt(topic_id=topic_id, memory=memory, citations=citations),
        session_key=f"zhishu:report:{topic_id}",
        channel="api",
        chat_id=f"report:{topic_id}",
    )
    payload = _extract_json_object(_normalize_response_text(response))
    report = StageReport(
        report_id=new_stage_report_id(),
        topic_id=topic_id,
        title=_normalize_optional_string(payload.get("title")) or "Stage Report",
        summary=_normalize_optional_string(payload.get("summary"))
        or "No summary was generated from the current materials.",
        key_points=_normalize_string_list(payload.get("key_points")),
        open_questions=(
            _normalize_string_list(payload.get("open_questions"))
            or memory.open_questions
        ),
        source_ids=used_source_ids,
        citations=citations,
    )
    store.append_stage_report(report)
    return report


def _report_chunk_rows(
    *,
    store: FileStore,
    topic_id: str,
    source_ids: list[str] | None,
    max_chunks: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    selected_source_ids = {item.strip() for item in (source_ids or []) if item.strip()}
    rows: list[dict[str, Any]] = []
    used_source_ids: list[str] = []
    for source in store.list_sources(topic_id=topic_id):
        if selected_source_ids and source.source_id not in selected_source_ids:
            continue
        source_used = False
        for chunk in store.get_chunks(source.source_id):
            if int(chunk.available_int) != 1:
                continue
            rows.append(
                {
                    "source_id": chunk.source_id,
                    "chunk_id": chunk.chunk_id,
                    "title": chunk.title,
                    "section_path": chunk.section_path,
                    "citation_anchor": chunk.citation_anchor,
                    "snippet": chunk.text[:220],
                }
            )
            source_used = True
            if len(rows) >= max(max_chunks, 1):
                break
        if source_used:
            used_source_ids.append(source.source_id)
        if len(rows) >= max(max_chunks, 1):
            break
    return rows, used_source_ids


def _build_report_prompt(*, topic_id: str, memory, citations: list[dict[str, Any]]) -> str:
    evidence_lines = []
    for index, row in enumerate(citations, start=1):
        evidence_lines.append(
            "\n".join(
                [
                    f"[{index}] source_id: {row['source_id']}",
                    f"chunk_id: {row['chunk_id']}",
                    f"title: {row['title']}",
                    (
                        "section_path: "
                        f"{' > '.join(row['section_path']) if row['section_path'] else '(root)'}"
                    ),
                    f"citation_anchor: {row['citation_anchor'] or '(none)'}",
                    f"snippet: {row['snippet']}",
                ]
            )
        )
    return "\n\n".join(
        [
            "你是知枢的阶段报告生成器。",
            "你要基于 topic memory 和给定证据，生成一份简洁、可引用的阶段报告。",
            "只输出 JSON，不要输出解释，不要输出 Markdown 代码块。",
            "JSON schema:",
            '{"title":str,"summary":str,"key_points":[str],"open_questions":[str]}',
            f"topic_id: {topic_id}",
            f"reading_progress: {memory.reading_progress}",
            f"core_concepts: {memory.core_concepts}",
            f"open_questions: {memory.open_questions}",
            f"stage_summaries: {memory.stage_summaries}",
            f"misconceptions: {memory.misconceptions}",
            "证据如下：",
            "\n\n".join(evidence_lines),
        ]
    )


def _normalize_response_text(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "content"):
        return str(getattr(value, "content") or "")
    return str(value)


def _extract_json_object(text: str) -> dict[str, Any]:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate)
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", candidate, re.DOTALL)
        if not match:
            return {}
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _normalize_optional_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None
