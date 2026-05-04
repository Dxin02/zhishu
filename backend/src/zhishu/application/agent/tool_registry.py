from __future__ import annotations

from typing import Any

from zhishu.application.agent.tools import RetrieveKnowledgeTool


class AgentToolRegistry:
    """Registers only the tools needed by Zhishu, not general-purpose system tools."""

    def __init__(self, tools: dict[str, Any] | None = None) -> None:
        self._tools: dict[str, Any] = {}
        if tools:
            self._tools.update(tools)
        if "retrieve_knowledge" not in self._tools:
            self._tools["retrieve_knowledge"] = RetrieveKnowledgeTool()

    def register(self, tool: Any) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[str]:
        return list(self._tools)

    def list_tool_definitions(self) -> list[dict[str, Any]]:
        definitions: list[dict[str, Any]] = []
        for tool in self._tools.values():
            definition = getattr(tool, "definition", None)
            if definition is not None:
                definitions.append(definition)
        return definitions

    async def execute(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        tool = self._tools[tool_name]
        execute = getattr(tool, "execute", None)
        if execute is None:
            raise RuntimeError(f"Tool {tool_name} is not executable")
        return await execute(**kwargs)
