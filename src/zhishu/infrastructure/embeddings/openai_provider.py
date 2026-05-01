"""OpenAI Embedding 适配层。

这一层只解决“文本 -> 稠密向量”的外部服务调用问题，不处理 chunk、索引或检索策略。
这样后续替换成本地 embedding、BGE、Qwen Embedding 时，只需要实现同一个接口。
"""

from __future__ import annotations

import os

import httpx

try:  # pragma: no cover - CI 未安装 openai 时也要允许项目正常导入
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore[assignment]

from . import EmbeddingProvider


class EmbeddingConfigurationError(RuntimeError):
    """Embedding provider 配置不完整或依赖缺失。"""


class OpenAIEmbeddingProvider:
    """基于 OpenAI Embeddings API 的 provider。

    client 通过构造函数注入，方便测试使用 fake client，也避免业务层知道具体 SDK。
    """

    def __init__(self, *, client, model: str, batch_size: int = 10) -> None:
        self.client = client
        self.model = model
        self.batch_size = max(int(batch_size), 1)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            response = self.client.embeddings.create(model=self.model, input=batch)
            vectors.extend(list(item.embedding) for item in response.data)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        response = self.client.embeddings.create(model=self.model, input=[text])
        return list(response.data[0].embedding)


def build_embedding_provider_from_env(*, env: dict[str, str] | None = None) -> EmbeddingProvider:
    """从环境变量构建 embedding provider。

    支持 embedding 专用配置，避免 chat LLM 与 embedding 共享同一个 OpenAI 兼容端点。
    优先级为：
    1. `ZHISHU_EMBEDDING_API_KEY / ZHISHU_EMBEDDING_BASE_URL`
    2. `DASHSCOPE_API_KEY / DASHSCOPE_BASE_URL`
    3. `ZHISHU_OPENAI_API_KEY / ZHISHU_OPENAI_BASE_URL / OPENAI_*`
    """

    # `env={}` 应表示“显式传入空环境”，不能因为空字典是假值就偷偷回退到进程环境。
    # 否则测试、评测脚本和真实运行会共享本地 `.env` 污染，导致结果不可复现。
    source = env if env is not None else os.environ
    provider_name = (source.get("ZHISHU_EMBEDDING_PROVIDER", "openai") or "openai").strip().lower()
    if provider_name != "openai":
        raise EmbeddingConfigurationError(
            f"Unsupported ZHISHU_EMBEDDING_PROVIDER '{provider_name}'"
        )

    if OpenAI is None:
        raise EmbeddingConfigurationError("openai package is required for OpenAI embeddings")

    embedding_api_key = (source.get("ZHISHU_EMBEDDING_API_KEY") or "").strip()
    dashscope_api_key = (source.get("DASHSCOPE_API_KEY") or "").strip()
    openai_api_key = (
        source.get("ZHISHU_OPENAI_API_KEY") or source.get("OPENAI_API_KEY") or ""
    ).strip()
    embedding_base_url = (source.get("ZHISHU_EMBEDDING_BASE_URL") or "").strip()
    dashscope_base_url = (source.get("DASHSCOPE_BASE_URL") or "").strip()
    openai_base_url = (
        source.get("ZHISHU_OPENAI_BASE_URL") or source.get("OPENAI_BASE_URL") or ""
    ).strip()
    selected_api_key = embedding_api_key or dashscope_api_key or openai_api_key
    is_dashscope = (
        bool(embedding_base_url and "dashscope.aliyuncs.com" in embedding_base_url)
        or bool(dashscope_base_url)
        or (not embedding_api_key and bool(dashscope_api_key))
        or "dashscope.aliyuncs.com" in openai_base_url
    )

    if embedding_base_url:
        base_url = embedding_base_url
    elif dashscope_api_key or dashscope_base_url:
        base_url = dashscope_base_url or "https://dashscope.aliyuncs.com/compatible-mode/v1"
    else:
        base_url = openai_base_url or None
    if not selected_api_key:
        raise EmbeddingConfigurationError("Missing OPENAI_API_KEY for OpenAI embeddings")
    model = (
        source.get("ZHISHU_EMBEDDING_MODEL")
        or source.get("RAGFLOW_DEFAULT_EMBEDDING_MODEL")
        or source.get("OPENAI_EMBEDDING_MODEL")
        or "text-embedding-3-small"
    ).split("@", 1)[0].strip()

    http_proxy = (
        source.get("HTTPS_PROXY")
        or source.get("https_proxy")
        or source.get("HTTP_PROXY")
        or source.get("http_proxy")
        or ""
    ).strip() or None
    http_client_kwargs: dict[str, object] = {"timeout": 120.0, "trust_env": False}
    if http_proxy:
        http_client_kwargs["proxy"] = http_proxy

    client = OpenAI(
        api_key=selected_api_key,
        base_url=base_url,
        http_client=httpx.Client(**http_client_kwargs),
    )
    return OpenAIEmbeddingProvider(
        client=client,
        model=model,
        batch_size=10 if is_dashscope else 32,
    )
