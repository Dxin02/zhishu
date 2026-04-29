import pytest

from zhishu.infrastructure.embeddings.openai_provider import (
    EmbeddingConfigurationError,
    OpenAIEmbeddingProvider,
    build_embedding_provider_from_env,
)


class _FakeEmbeddingsAPI:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, *, model, input):
        self.calls.append({"model": model, "input": input})
        rows = []
        for text in input:
            rows.append(type("EmbeddingRow", (), {"embedding": [float(len(text)), 1.0]})())
        return type("EmbeddingResponse", (), {"data": rows})()


class _FakeOpenAIClient:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.embeddings = _FakeEmbeddingsAPI()


def test_build_embedding_provider_requires_openai_api_key() -> None:
    with pytest.raises(EmbeddingConfigurationError, match="OPENAI_API_KEY"):
        build_embedding_provider_from_env(env={"ZHISHU_EMBEDDING_PROVIDER": "openai"})


def test_build_embedding_provider_uses_explicit_empty_env_instead_of_process_env() -> None:
    with pytest.raises(EmbeddingConfigurationError, match="OPENAI_API_KEY"):
        build_embedding_provider_from_env(env={})


def test_openai_embedding_provider_uses_configured_model_and_base_url(monkeypatch) -> None:
    monkeypatch.setattr(
        "zhishu.infrastructure.embeddings.openai_provider.OpenAI",
        _FakeOpenAIClient,
    )

    provider = build_embedding_provider_from_env(
        env={
            "ZHISHU_EMBEDDING_PROVIDER": "openai",
            "OPENAI_API_KEY": "test-key",
            "OPENAI_BASE_URL": "https://example.com/v1",
            "ZHISHU_EMBEDDING_MODEL": "text-embedding-3-small",
        }
    )

    assert isinstance(provider, OpenAIEmbeddingProvider)
    assert provider.embed_query("agent") == [5.0, 1.0]
    assert provider.embed_documents(["rag", "memory"]) == [[3.0, 1.0], [6.0, 1.0]]
    assert provider.client.kwargs["api_key"] == "test-key"
    assert provider.client.kwargs["base_url"] == "https://example.com/v1"
    assert provider.client.kwargs["http_client"]
    assert provider.client.embeddings.calls[0]["model"] == "text-embedding-3-small"


def test_openai_embedding_provider_batches_dashscope_requests(monkeypatch) -> None:
    monkeypatch.setattr(
        "zhishu.infrastructure.embeddings.openai_provider.OpenAI",
        _FakeOpenAIClient,
    )

    provider = build_embedding_provider_from_env(
        env={
            "ZHISHU_EMBEDDING_PROVIDER": "openai",
            "DASHSCOPE_API_KEY": "dashscope-key",
            "RAGFLOW_DEFAULT_EMBEDDING_MODEL": "text-embedding-v4@Tongyi-Qianwen",
        }
    )

    vectors = provider.embed_documents([f"text-{index:02d}" for index in range(11)])

    assert len(vectors) == 11
    assert provider.model == "text-embedding-v4"
    assert provider.client.kwargs["base_url"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert len(provider.client.embeddings.calls) == 2
    assert len(provider.client.embeddings.calls[0]["input"]) == 10
    assert len(provider.client.embeddings.calls[1]["input"]) == 1
