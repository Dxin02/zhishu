import pytest

from zhishu.infrastructure.llm.openai_provider import (
    LLMConfigurationError,
    OpenAIChatCompletionLLM,
    build_chat_llm_from_env,
)


class _FakeMessage:
    content = "hello from llm"


class _FakeChoice:
    message = _FakeMessage()


class _FakeCompletions:
    def __init__(self) -> None:
        self.kwargs = {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        return type("Response", (), {"choices": [_FakeChoice()]})()


class _FakeClient:
    def __init__(self) -> None:
        self.chat = type("Chat", (), {"completions": _FakeCompletions()})()


def test_build_chat_llm_requires_openai_api_key() -> None:
    with pytest.raises(LLMConfigurationError, match="OPENAI_API_KEY"):
        build_chat_llm_from_env(env={"ZHISHU_LLM_PROVIDER": "openai"})


def test_build_chat_llm_uses_explicit_empty_env_instead_of_process_env() -> None:
    with pytest.raises(LLMConfigurationError, match="OPENAI_API_KEY"):
        build_chat_llm_from_env(env={})


@pytest.mark.asyncio
async def test_openai_chat_completion_llm_uses_chat_completions() -> None:
    client = _FakeClient()
    llm = OpenAIChatCompletionLLM(client=client, model="test-model")

    answer = await llm.complete([{"role": "user", "content": "hello"}])

    assert answer == "hello from llm"
    assert client.chat.completions.kwargs["model"] == "test-model"
    assert client.chat.completions.kwargs["messages"] == [{"role": "user", "content": "hello"}]
