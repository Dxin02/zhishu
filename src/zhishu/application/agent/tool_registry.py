from __future__ import annotations


class AgentToolRegistry:
    """Registers only the tools needed by Zhishu, not general-purpose system tools."""

    _ALLOWED_TOOLS = (
        "retrieve_knowledge",
        "preview_retrieval",
        "inspect_source",
        "list_sources",
        "get_topic_memory",
        "update_topic_memory",
        "create_stage_report",
    )

    def list_tools(self) -> list[str]:
        return list(self._ALLOWED_TOOLS)
