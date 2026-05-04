"""OpenAI Chat Completions 适配层。"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable

try:  # pragma: no cover - CI 未安装 openai 时也要允许项目正常导入
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore[assignment]


@runtime_checkable
class ChatLLM(Protocol):
    async def complete(self, messages: list[dict[str, str]]) -> str:
        """Return a final assistant answer for chat messages."""


@runtime_checkable
class StreamingChatLLM(ChatLLM, Protocol):
    async def stream_complete(
        self,
        messages: list[dict[str, str]],
        on_chunk: Callable[[str], Awaitable[None] | None],
    ) -> str:
        """Stream assistant deltas and return the final assistant answer."""


class LLMConfigurationError(RuntimeError):
    """LLM provider 配置不完整或依赖缺失。"""


class OpenAIChatCompletionLLM:
    def __init__(self, *, client, model: str) -> None:
        self.client = client
        self.model = model

    async def complete(self, messages: list[dict[str, str]]) -> str:
        response = self.client.chat.completions.create(model=self.model, messages=messages)
        choice = response.choices[0]
        return str(choice.message.content or "")

    async def stream_complete(
        self,
        messages: list[dict[str, str]],
        on_chunk: Callable[[str], Awaitable[None] | None],
    ) -> str:
        parts: list[str] = []
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=True,
        )
        for event in stream:
            if not event.choices:
                continue
            delta = event.choices[0].delta
            content = str(delta.content or "")
            if not content:
                continue
            parts.append(content)
            maybe_awaitable = on_chunk(content)
            if maybe_awaitable is not None:
                await maybe_awaitable
        return "".join(parts)


def build_chat_llm_from_env(*, env: dict[str, str] | None = None) -> ChatLLM:
    # 显式传入 `env={}` 时必须隔离宿主环境，避免本地 key 干扰测试和离线评测。
    source = env if env is not None else os.environ
    provider_name = (source.get("ZHISHU_LLM_PROVIDER", "openai") or "openai").strip().lower()
    if provider_name != "openai":
        raise LLMConfigurationError(f"Unsupported ZHISHU_LLM_PROVIDER '{provider_name}'")

    if OpenAI is None:
        raise LLMConfigurationError("openai package is required for OpenAI chat completions")

    api_key = (source.get("ZHISHU_OPENAI_API_KEY") or source.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        raise LLMConfigurationError("Missing OPENAI_API_KEY for OpenAI chat completions")

    base_url = (
        source.get("ZHISHU_OPENAI_BASE_URL") or source.get("OPENAI_BASE_URL") or ""
    ).strip() or None
    model = (
        source.get("ZHISHU_LLM_MODEL") or source.get("OPENAI_MODEL") or "gpt-4o-mini"
    ).strip()
    return OpenAIChatCompletionLLM(client=OpenAI(api_key=api_key, base_url=base_url), model=model)
