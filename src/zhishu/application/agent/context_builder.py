from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any


class ContextBuilder:
    """Builds model context from persona, user profile, topic memory, and evidence."""

    def build_direct_messages(
        self,
        *,
        content: str,
        intent: str,
        tools: list[str],
    ) -> list[dict[str, str]]:
        return [
            {
                "role": "system",
                "content": "\n".join(
                    [
                        "你是知枢的受控 AgentLoop。",
                        "只处理知识问答、学习陪伴、记忆和报告相关任务。",
                        f"intent: {intent}",
                        f"allowed_tools: {', '.join(tools)}",
                    ]
                ),
            },
            {"role": "user", "content": content},
        ]

    def build_topic_chat_messages(
        self,
        *,
        topic_id: str,
        session_id: str,
        query: str,
        rewritten_query: str,
        intent: str,
        tools: list[str],
        memory: Any,
        evidence: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        return [
            {
                "role": "system",
                "content": "\n".join(
                    [
                        "你是知枢的资料精读助手。你只能依据给定证据回答。",
                        "证据不足时必须明确说明“当前资料不足以支持这个回答”。",
                        "不要调用或暗示通用系统工具。",
                        f"intent: {intent}",
                        f"allowed_tools: {', '.join(tools)}",
                    ]
                ),
            },
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"topic_id: {topic_id}",
                        f"session_id: {session_id}",
                        f"原始问题: {query}",
                        f"检索改写: {rewritten_query}",
                        "topic memory:",
                        self._render_memory(memory),
                        "可用证据:",
                        self._render_evidence(evidence),
                    ]
                ),
            },
        ]

    def _render_memory(self, memory: Any) -> str:
        payload = asdict(memory) if is_dataclass(memory) else dict(memory or {})
        rows = []
        for key in (
            "core_concepts",
            "reading_progress",
            "open_questions",
            "stage_summaries",
            "misconceptions",
            "user_preferences",
        ):
            value = payload.get(key) or []
            if isinstance(value, list) and value:
                # 中文注释：topic memory 是压缩后的学习状态，不把知识库原文复制进长期记忆。
                rows.append(f"{key}: {', '.join(str(item) for item in value[:8])}")
        return "\n".join(rows) if rows else "(empty)"

    def _render_evidence(self, evidence: list[dict[str, Any]]) -> str:
        rows = []
        for index, item in enumerate(evidence[:8], start=1):
            section_path = item.get("section_path") or []
            rows.append(
                "\n".join(
                    [
                        f"[{index}] title: {item.get('title') or '(untitled)'}",
                        f"source_id: {item.get('source_id') or ''}",
                        f"chunk_id: {item.get('chunk_id') or ''}",
                        (
                            "section_path: "
                            f"{' > '.join(section_path) if section_path else '(root)'}"
                        ),
                        f"citation_anchor: {item.get('citation_anchor') or '(none)'}",
                        f"snippet: {item.get('snippet') or ''}",
                    ]
                )
            )
        # 中文注释：上下文压缩边界在这里，首版只带前若干条 citation snippet，避免整库灌入模型。
        return "\n\n".join(rows) if rows else "(none)"
