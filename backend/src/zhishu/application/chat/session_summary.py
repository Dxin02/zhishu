from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from zhishu.domain.sessions import ChatMessage


SUMMARY_SCHEMA = "zhishu.session_summary.v1"
ENTITY_PATTERN = re.compile(r"\b[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*\b")
ENTITY_STOPWORDS = {
    "Abstract",
    "Acknowledgements",
    "References",
    "Introduction",
    "Conclusion",
    "Table",
    "Figure",
    "Training",
    "Following",
    "Key",
    "Value",
    "Random",
    "However",
    "Under",
    "Rather",
    "Beyond",
    "Conditioning",
    "In",
    "As",
    "The",
    "This",
    "Is",
    "What",
    "How",
}


@dataclass(slots=True)
class SessionSummary:
    topic: str | None = None
    user_goal: str | None = None
    current_focus: str | None = None
    known_facts: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    active_entities: list[str] = field(default_factory=list)
    active_sources: list[str] = field(default_factory=list)
    last_discussed_sections: list[str] = field(default_factory=list)
    compacted_history: list[str] = field(default_factory=list)

    def to_text(self) -> str:
        payload = {"schema": SUMMARY_SCHEMA, **asdict(self)}
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_text(cls, value: str | None) -> "SessionSummary":
        text = (value or "").strip()
        if not text:
            return cls()
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return cls(current_focus=text[:240])
        if not isinstance(payload, dict):
            return cls(current_focus=text[:240])
        return cls(
            topic=_optional_str(payload.get("topic")),
            user_goal=_optional_str(payload.get("user_goal")),
            current_focus=_optional_str(payload.get("current_focus")),
            known_facts=_string_list(payload.get("known_facts")),
            open_questions=_string_list(payload.get("open_questions")),
            active_entities=_string_list(payload.get("active_entities")),
            active_sources=_string_list(payload.get("active_sources")),
            last_discussed_sections=_string_list(payload.get("last_discussed_sections")),
            compacted_history=_string_list(payload.get("compacted_history")),
        )


@dataclass(slots=True)
class SessionContext:
    summary: SessionSummary
    history: list[dict[str, Any]]
    retrieval_hint: str


def build_session_context(
    *,
    summary_text: str,
    messages: list[ChatMessage],
    max_messages: int = 14,
    max_chars: int = 64000,
) -> SessionContext:
    summary = _merge_compacted_history(
        SessionSummary.from_text(summary_text),
        messages=messages,
        max_messages=max_messages,
    )
    return SessionContext(
        summary=summary,
        history=select_session_history(
            messages,
            max_messages=max_messages,
            max_chars=max_chars,
        ),
        retrieval_hint=build_retrieval_hint(summary),
    )


def select_session_history(
    messages: list[ChatMessage],
    *,
    max_messages: int = 14,
    max_chars: int = 64000,
) -> list[dict[str, Any]]:
    selected: list[ChatMessage] = []
    total_chars = 0
    for message in reversed(messages):
        content = " ".join(message.content.split()).strip()
        if not content:
            continue
        next_total = total_chars + len(content)
        if selected and (len(selected) >= max_messages or next_total > max_chars):
            break
        if not selected and next_total > max_chars:
            content = content[:max_chars].rstrip()
            next_total = len(content)
            message = ChatMessage(
                role=message.role,
                content=content,
                created_at=message.created_at,
                metadata=dict(message.metadata),
            )
        selected.append(message)
        total_chars = next_total

    return [_message_to_dict(message) for message in reversed(selected)]


def update_session_summary(
    *,
    prior: SessionSummary,
    query: str,
    answer: str,
    citations: list[dict[str, Any]],
    max_items: int = 8,
) -> SessionSummary:
    current_focus = " ".join(query.split()).strip()[:240] or prior.current_focus
    entities = _merge_unique(
        prior.active_entities,
        _extract_entities(query),
        _extract_entities(answer),
        *[
            _extract_entities(
                " ".join(
                    str(part)
                    for part in (
                        citation.get("title") or "",
                        citation.get("snippet") or "",
                    )
                )
            )
            for citation in _useful_citations(citations)
        ],
        max_items=max_items,
    )
    active_sources = _merge_unique(
        prior.active_sources,
        [
            str(citation.get("source_id") or "").strip()
            for citation in _useful_citations(citations)
        ],
        max_items=max_items,
    )
    sections = _merge_unique(
        prior.last_discussed_sections,
        [
            " > ".join(str(part) for part in (citation.get("section_path") or []) if part)
            for citation in _useful_citations(citations)
        ],
        max_items=max_items,
    )
    facts = _merge_unique(
        prior.known_facts,
        [_fact_from_citation(citation) for citation in _useful_citations(citations)],
        max_items=max_items,
    )
    open_questions = list(prior.open_questions)
    if _is_open_question(query=query, answer=answer, citations=citations):
        open_questions = _merge_unique(open_questions, [current_focus or query], max_items=max_items)
    else:
        normalized_focus = (current_focus or "").lower()
        open_questions = [
            item for item in open_questions if item.lower() != normalized_focus
        ][-max_items:]

    return SessionSummary(
        topic=prior.topic or _infer_topic(entities, _useful_citations(citations)),
        user_goal=prior.user_goal,
        current_focus=current_focus,
        known_facts=facts,
        open_questions=open_questions,
        active_entities=entities,
        active_sources=active_sources,
        last_discussed_sections=sections,
    )


def build_retrieval_hint(summary: SessionSummary) -> str:
    parts = []
    if summary.topic:
        parts.append(f"topic: {summary.topic}")
    if summary.current_focus:
        parts.append(f"focus: {summary.current_focus}")
    if summary.active_entities:
        parts.append(f"entities: {', '.join(summary.active_entities[:8])}")
    if summary.last_discussed_sections:
        parts.append(f"sections: {' | '.join(summary.last_discussed_sections[:4])}")
    if summary.open_questions:
        parts.append(f"open: {' | '.join(summary.open_questions[:3])}")
    if summary.compacted_history:
        parts.append(f"history: {' | '.join(summary.compacted_history[:4])}")
    return "\n".join(parts)


def format_session_summary_for_prompt(summary_text: str) -> str:
    text = (summary_text or "").strip()
    if not text:
        return "(none)"
    summary = SessionSummary.from_text(text)
    if summary == SessionSummary() and text:
        return text
    lines = []
    if summary.topic:
        lines.append(f"topic: {summary.topic}")
    if summary.user_goal:
        lines.append(f"user_goal: {summary.user_goal}")
    if summary.current_focus:
        lines.append(f"current_focus: {summary.current_focus}")
    if summary.active_entities:
        lines.append(f"active_entities: {', '.join(summary.active_entities[:8])}")
    if summary.last_discussed_sections:
        lines.append(
            f"last_discussed_sections: {' | '.join(summary.last_discussed_sections[:4])}"
        )
    if summary.known_facts:
        lines.append("known_facts:")
        lines.extend(f"- {fact}" for fact in summary.known_facts[:5])
    if summary.open_questions:
        lines.append("open_questions:")
        lines.extend(f"- {question}" for question in summary.open_questions[:3])
    if summary.compacted_history:
        lines.append("compacted_history:")
        lines.extend(f"- {item}" for item in summary.compacted_history[:6])
    return "\n".join(lines) if lines else text


def _merge_compacted_history(
    summary: SessionSummary,
    *,
    messages: list[ChatMessage],
    max_messages: int,
) -> SessionSummary:
    overflow = max(len(messages) - max_messages, 0)
    if overflow <= 0:
        return summary
    compacted = _summarize_older_messages(messages[:overflow])
    if not compacted:
        return summary
    return SessionSummary(
        topic=summary.topic,
        user_goal=summary.user_goal,
        current_focus=summary.current_focus,
        known_facts=summary.known_facts,
        open_questions=summary.open_questions,
        active_entities=_merge_unique(
            summary.active_entities,
            *[_extract_entities(" ".join(message.content.split()).strip()) for message in messages],
            *[_extract_entities(item) for item in compacted],
            max_items=10,
        ),
        active_sources=summary.active_sources,
        last_discussed_sections=summary.last_discussed_sections,
        compacted_history=_merge_unique(summary.compacted_history, compacted, max_items=8),
    )


def _summarize_older_messages(messages: list[ChatMessage]) -> list[str]:
    rows: list[str] = []
    for message in messages:
        content = " ".join(message.content.split()).strip()
        if not content:
            continue
        role = "user" if message.role == "user" else "assistant"
        rows.append(f"{role}: {content[:160]}")
    return rows[-8:]


def _message_to_dict(message: ChatMessage) -> dict[str, Any]:
    return {
        "role": message.role,
        "content": message.content,
        "created_at": message.created_at.isoformat(),
        "metadata": dict(message.metadata),
    }


def _optional_str(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _merge_unique(*groups: list[str], max_items: int) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            normalized = " ".join(str(item).split()).strip()
            if not normalized:
                continue
            key = normalized.lower()
            if key in seen:
                continue
            seen.add(key)
            merged.append(normalized)
    return merged[:max_items]


def _extract_entities(text: str) -> list[str]:
    entities = []
    for match in ENTITY_PATTERN.findall(text or ""):
        if len(match) <= 1:
            continue
        if match in ENTITY_STOPWORDS:
            continue
        if match.endswith("."):
            continue
        entities.append(match)
    return entities


def _fact_from_citation(citation: dict[str, Any]) -> str:
    snippet = " ".join(str(citation.get("snippet") or "").split()).strip()
    if not snippet:
        return ""
    sentences = re.split(r"(?<=[.!?。！？])\s+", snippet)
    for sentence in sentences:
        if len(sentence) < 30:
            continue
        if any(char.isdigit() for char in sentence) or "EAGLE" in sentence:
            return sentence[:260].rstrip()
    for sentence in sentences:
        if len(sentence) >= 30:
            return sentence[:260].rstrip()
    return ""


def _infer_topic(entities: list[str], citations: list[dict[str, Any]]) -> str | None:
    for citation in citations:
        title = str(citation.get("title") or "").strip()
        if title and "DFlash" in title:
            return "DFlash"
    for entity in entities:
        if entity.lower() not in {"what", "how", "under", "in"}:
            return entity
    for citation in citations:
        title = str(citation.get("title") or "").strip()
        if title:
            return title[:120]
    return None


def _is_open_question(
    *,
    query: str,
    answer: str,
    citations: list[dict[str, Any]],
) -> bool:
    if not query.strip().endswith("?") and "？" not in query:
        return False
    lowered_answer = answer.lower()
    insufficient_markers = (
        "当前资料不足",
        "资料不足",
        "无法从资料",
        "not enough",
        "insufficient",
        "cannot determine",
    )
    return not citations or any(marker in lowered_answer for marker in insufficient_markers)


def _useful_citations(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        citation
        for citation in citations
        if not _is_reference_section(citation.get("section_path") or [])
    ]


def _is_reference_section(section_path: list[Any]) -> bool:
    joined = " ".join(str(part) for part in section_path)
    return any(marker in joined for marker in ("Acknowledgements", "References"))
