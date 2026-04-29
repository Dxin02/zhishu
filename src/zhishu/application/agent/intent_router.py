from __future__ import annotations


class IntentRouter:
    """Classifies a user turn into controlled intents for the conversation loop."""

    def route(self, message: str) -> str:
        text = message.lower()
        if any(keyword in text for keyword in ("report", "报告", "总结报告", "阶段")):
            return "report_generation"
        if any(keyword in text for keyword in ("memory", "记忆", "复盘", "反思")):
            return "memory_reflection"
        if any(keyword in text for keyword in ("source", "资料", "文档", "导入")):
            return "source_management"
        if any(keyword in text for keyword in ("学习", "怎么学", "计划", "陪")):
            return "study_companion"
        return "knowledge_qa"
