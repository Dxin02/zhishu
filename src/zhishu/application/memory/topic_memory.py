from __future__ import annotations

import json
import re
from typing import Any

from zhishu.core.time import utc_now
from zhishu.domain.memory import TopicMemory
from zhishu.infrastructure.storage.file_store import FileStore


def get_topic_memory(*, store: FileStore, topic_id: str) -> TopicMemory:
    return store.get_topic_memory(topic_id) or TopicMemory(topic_id=topic_id)


async def refresh_topic_memory(
    *,
    store: FileStore,
    topic_id: str,
    agent_loop: Any,
    source_ids: list[str] | None = None,
    max_chunks: int = 8,
) -> TopicMemory:
    """刷新 topic 级长期记忆。

    记忆只沉淀学习状态、偏好和未解决问题，不存整段原文。原文仍然属于 KB/chunks。
    这样可以避免把知识库和用户记忆混在一起，后续也方便用户人工纠正记忆。
    """

    chunk_rows = _chunk_rows_for_topic(
        store=store,
        topic_id=topic_id,
        source_ids=source_ids,
        max_chunks=max_chunks,
    )
    if not chunk_rows:
        memory = TopicMemory(
            topic_id=topic_id,
            reading_progress=["No indexed materials available yet."],
        )
        store.save_topic_memory(memory)
        return memory

    response = await agent_loop.process_direct(
        content=_build_memory_prompt(topic_id=topic_id, chunk_rows=chunk_rows),
        session_key=f"zhishu:memory:{topic_id}",
        channel="api",
        chat_id=f"memory:{topic_id}",
    )
    payload = _extract_json_object(_normalize_response_text(response))
    memory = TopicMemory(
        topic_id=topic_id,
        core_concepts=_normalize_string_list(payload.get("core_concepts")),
        reading_progress=_normalize_string_list(payload.get("reading_progress")),
        open_questions=_normalize_string_list(payload.get("open_questions")),
        stage_summaries=_normalize_string_list(payload.get("stage_summaries")),
        misconceptions=_normalize_string_list(payload.get("misconceptions")),
        user_preferences=_normalize_string_list(payload.get("user_preferences")),
        last_updated_at=utc_now(),
    )
    store.save_topic_memory(memory)
    return memory


def _chunk_rows_for_topic(
    *,
    store: FileStore,
    topic_id: str,
    source_ids: list[str] | None,
    max_chunks: int,
) -> list[dict[str, Any]]:
    selected_source_ids = {item.strip() for item in (source_ids or []) if item.strip()}
    rows: list[dict[str, Any]] = []
    for source in store.list_sources(topic_id=topic_id):
        if selected_source_ids and source.source_id not in selected_source_ids:
            continue
        for chunk in store.get_chunks(source.source_id):
            if int(chunk.available_int) != 1:
                continue
            rows.append(
                {
                    "source_id": chunk.source_id,
                    "title": chunk.title,
                    "section_path": (
                        " > ".join(chunk.section_path)
                        if chunk.section_path
                        else "(root)"
                    ),
                    "citation_anchor": chunk.citation_anchor or "(none)",
                    "text": chunk.text,
                }
            )
            if len(rows) >= max(max_chunks, 1):
                return rows
    return rows


def _build_memory_prompt(*, topic_id: str, chunk_rows: list[dict[str, Any]]) -> str:
    evidence_lines = []
    for index, row in enumerate(chunk_rows, start=1):
        evidence_lines.append(
            "\n".join(
                [
                    f"[{index}] source_id: {row['source_id']}",
                    f"title: {row['title']}",
                    f"section_path: {row['section_path']}",
                    f"citation_anchor: {row['citation_anchor']}",
                    f"text: {row['text']}",
                ]
            )
        )

    return "\n\n".join(
        [
            "你是知枢的 topic memory 刷新器。",
            "你要根据给定资料片段提炼学习状态，而不是复述原文。",
            "只输出 JSON，不要输出解释，不要输出 Markdown 代码块。",
            "JSON schema:",
            (
                '{"core_concepts":[str],"reading_progress":[str],"open_questions":[str],'
                '"stage_summaries":[str],"misconceptions":[str],"user_preferences":[str]}'
            ),
            f"topic_id: {topic_id}",
            "资料片段如下：",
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
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    rows = []
    for item in value:
        if not isinstance(item, str):
            continue
        normalized = item.strip()
        if normalized:
            rows.append(normalized)
    return rows
