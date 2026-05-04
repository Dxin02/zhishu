from __future__ import annotations


class IntentRouter:
    """Classifies a user turn into controlled intents for the conversation loop."""

    def route(self, message: str) -> str:
        text = message.lower()
        if any(keyword in text for keyword in ("source", "资料", "文档", "导入")):
            return "source_management"
        if any(keyword in text for keyword in ("学习", "怎么学", "计划", "陪")):
            return "study_companion"
        return "knowledge_qa"
