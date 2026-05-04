from __future__ import annotations

from typing import Any

from zhishu.application.chat.session_summary import format_session_summary_for_prompt


class ContextBuilder:
    """Builds bounded model context from the current turn, evidence, and allowed tools."""

    def build_direct_messages(
        self,
        *,
        content: str,
        history: list[dict[str, str]] | None,
        intent: str,
        tools: list[str],
    ) -> list[dict[str, str]]:
        history_rows = []
        for item in history or []:
            role = str(item.get("role") or "").strip()
            message = str(item.get("content") or "").strip()
            if role not in {"user", "assistant"} or not message:
                continue
            history_rows.append(f"{role}: {message}")
        return [
            {
                "role": "system",
                "content": "\n".join(
                    [
                        "你是知枢的受控 AgentLoop。",
                        "只处理知识问答、学习陪伴、记忆和报告相关任务。",
                        "当前没有资料库约束时，按普通对话方式回答，但仍保持简洁、准确、可执行。",
                        f"intent: {intent}",
                        f"allowed_tools: {', '.join(tools)}",
                    ]
                ),
            },
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        "recent_history:",
                        "\n".join(history_rows[-8:]) if history_rows else "(none)",
                        f"当前问题: {content}",
                    ]
                ),
            },
        ]

    def build_space_chat_messages(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        rewritten_query: str,
        intent: str,
        tools: list[str],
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
                        f"space_id: {space_id}",
                        f"session_id: {session_id}",
                        f"原始问题: {query}",
                        f"检索改写: {rewritten_query}",
                        "可用证据:",
                        self._render_evidence(evidence),
                    ]
                ),
            },
        ]

    def build_direct_space_messages(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        history: list[dict[str, Any]],
        session_summary: str,
        tools: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        formatted_summary = format_session_summary_for_prompt(session_summary)
        return [
            {
                "role": "system",
                "content": "\n".join(
                    [
                        "你是知枢的受控资料助手。",
                        "当前轮次允许不调用工具直接回复，但只能用于承接上下文、确认或简短继续。",
                        "如果问题需要资料事实支撑，你必须先检索。",
                        f"allowed_tools: {', '.join(tool['name'] for tool in tools)}",
                    ]
                ),
            },
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"space_id: {space_id}",
                        f"session_id: {session_id}",
                        f"session_summary: {formatted_summary}",
                        "recent_history:",
                        self._render_history(history),
                        f"当前问题: {query}",
                    ]
                ),
            },
        ]

    def build_grounded_space_messages(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        history: list[dict[str, Any]],
        session_summary: str,
        tools: list[dict[str, Any]],
        tool_result: dict[str, Any],
    ) -> list[dict[str, str]]:
        citations = tool_result.get("citations") or []
        related_hits = tool_result.get("related_hits") or []
        rewritten_query = str(tool_result.get("rewritten_query") or query)
        formatted_summary = format_session_summary_for_prompt(session_summary)
        return [
            {
                "role": "system",
                "content": "\n".join(
                    [
                        "你是知枢的资料精读助手。",
                        "回答时先给出资料直接支持的结论，并优先引用当前证据。",
                        "如果资料较少但问题仍值得继续解释，可以再给出基于现有资料的解释性补充。",
                        "数字、对比结论和原文引用只能来自“可用证据”，不能来自“补充上下文”。",
                        "解释性补充必须和资料内结论明确区分，不要把解释性补充伪装成资料原文结论。",
                        "如果资料连核心结论都不足，请明确说明“当前资料不足以直接支持完整回答”。",
                        f"allowed_tools: {', '.join(tool['name'] for tool in tools)}",
                    ]
                ),
            },
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"space_id: {space_id}",
                        f"session_id: {session_id}",
                        f"session_summary: {formatted_summary}",
                        "recent_history:",
                        self._render_history(history),
                        f"原始问题: {query}",
                        f"检索改写: {rewritten_query}",
                        "可用证据:",
                        self._render_evidence(citations),
                        "补充上下文:",
                        self._render_related_hits(related_hits),
                    ]
                ),
            },
        ]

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

    def _render_history(self, history: list[dict[str, Any]]) -> str:
        rows = []
        for item in history[-6:]:
            role = str(item.get("role") or "unknown")
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            rows.append(f"{role}: {content}")
        return "\n".join(rows) if rows else "(none)"

    def _render_related_hits(self, related_hits: list[dict[str, Any]]) -> str:
        rows = []
        for index, item in enumerate(related_hits[:2], start=1):
            section_path = item.get("section_path") or []
            rows.append(
                "\n".join(
                    [
                        f"[{index}] title: {item.get('title') or '(untitled)'}",
                        (
                            "section_path: "
                            f"{' > '.join(section_path) if section_path else '(root)'}"
                        ),
                        f"snippet: {item.get('snippet') or ''}",
                    ]
                )
            )
        return "\n\n".join(rows) if rows else "(none)"
