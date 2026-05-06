"""Embedding provider 适配层。

这一层只解决“输入 -> 稠密向量”的 provider 适配问题，不处理 chunk、索引或检索策略。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import httpx

try:  # pragma: no cover - CI 未安装 openai 时也要允许项目正常导入
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore[assignment]

from . import EmbeddingInput, EmbeddingProvider


class EmbeddingConfigurationError(RuntimeError):
    """Embedding provider 配置不完整或依赖缺失。"""


def embedding_profile_from_env(*, env: dict[str, str] | None = None) -> dict[str, str]:
    """解析当前 embedding 路线，不实例化真实模型。"""

    source = env if env is not None else os.environ
    provider_name = (source.get("ZHISHU_EMBEDDING_PROVIDER", "qwen3_vl_embedding") or "qwen3_vl_embedding").strip().lower()
    if provider_name in {"qwen3_vl", "qwen3_vl_embedding"}:
        model_name = (
            source.get("ZHISHU_QWEN3_VL_MODEL_NAME")
            or source.get("ZHISHU_EMBEDDING_MODEL")
            or "Qwen/Qwen3-VL-Embedding-2B"
        ).strip()
        return {
            "route": "multimodal",
            "provider": "qwen3_vl_embedding",
            "model": model_name,
            "supports_multimodal": "true",
        }
    if provider_name == "gme_qwen2_vl":
        model_name = (
            source.get("ZHISHU_GME_MODEL_NAME")
            or source.get("ZHISHU_EMBEDDING_MODEL")
            or "Alibaba-NLP/gme-Qwen2-VL-2B-Instruct"
        ).strip()
        return {
            "route": "multimodal",
            "provider": "gme_qwen2_vl",
            "model": model_name,
            "supports_multimodal": "true",
        }
    model = (
        source.get("ZHISHU_EMBEDDING_MODEL")
        or source.get("RAGFLOW_DEFAULT_EMBEDDING_MODEL")
        or source.get("OPENAI_EMBEDDING_MODEL")
        or "text-embedding-3-small"
    ).split("@", 1)[0].strip()
    return {
        "route": "text",
        "provider": "openai",
        "model": model,
        "supports_multimodal": "false",
    }


def embedding_runtime_status_from_env(*, env: dict[str, str] | None = None) -> dict[str, str]:
    """返回当前 embedding 路线的配置与运行时可用性。"""

    profile = embedding_profile_from_env(env=env)
    source = env if env is not None else os.environ
    status = {
        **profile,
        "configured_device": "",
        "available": "unknown",
        "detail": "",
    }
    if profile["provider"] != "qwen3_vl_embedding":
        status["available"] = "true"
        return status

    device = (source.get("ZHISHU_QWEN3_VL_DEVICE") or "cuda").strip().lower() or "cuda"
    status["configured_device"] = device
    try:
        _validate_qwen3_vl_runtime(source, device=device)
    except EmbeddingConfigurationError as exc:
        status["available"] = "false"
        status["detail"] = str(exc)
        return status
    status["available"] = "true"
    return status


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

    def embed_items(self, items: list[EmbeddingInput]) -> list[list[float]]:
        return self.embed_documents([item.text for item in items])


class GMEQwen2VLEmbeddingProvider:
    """基于本地 GME-Qwen2-VL 的多模态 embedding provider。"""

    def __init__(
        self,
        *,
        model: Any,
        model_name: str,
        device: str = "cpu",
        query_prompt: str = "",
        backend: str = "sentence_transformer",
    ) -> None:
        self.model = model
        self.model_name = model_name
        self.device = device
        self.query_prompt = query_prompt.strip()
        self.backend = backend

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._encode([{"text": text} for text in texts])

    def embed_query(self, text: str) -> list[float]:
        query_text = text.strip()
        if self.query_prompt:
            query_text = f"{self.query_prompt}\n\n{query_text}".strip()
        return self._encode([{"text": query_text}])[0]

    def embed_items(self, items: list[EmbeddingInput]) -> list[list[float]]:
        encoded_inputs = [self._item_to_model_input(item) for item in items]
        return self._encode(encoded_inputs)

    def _item_to_model_input(self, item: EmbeddingInput) -> dict[str, str]:
        payload: dict[str, str] = {}
        if item.text.strip():
            payload["text"] = item.text
        if item.modality in {"image", "figure", "chart"} and item.image_path.strip():
            payload["image"] = item.image_path
        if not payload:
            payload["text"] = ""
        return payload

    def _encode(self, inputs: list[dict[str, str]]) -> list[list[float]]:
        if self.backend == "local_gme_qwen2_vl":
            if hasattr(self.model, "embed"):
                rows = []
                for item in inputs:
                    embedding = self.model.embed(
                        texts=[item.get("text")],
                        images=[item.get("image")],
                        instruction=self.query_prompt or None,
                        is_query=True,
                    )
                    rows.append(embedding[0])
            elif hasattr(self.model, "get_fused_embeddings"):
                texts = [item.get("text") for item in inputs]
                images = [item.get("image") for item in inputs]
                rows = self.model.get_fused_embeddings(
                    texts=texts,
                    images=images,
                    instruction=self.query_prompt or None,
                    show_progress_bar=False,
                )
            else:  # pragma: no cover
                raise EmbeddingConfigurationError("Unsupported local GME-Qwen2-VL backend")
        elif hasattr(self.model, "encode"):
            rows = self.model.encode(inputs, convert_to_numpy=False)
        elif hasattr(self.model, "get_fused_embeddings"):
            texts = [item.get("text") for item in inputs]
            images = [item.get("image") for item in inputs]
            rows = self.model.get_fused_embeddings(
                texts=texts,
                images=images,
                instruction=self.query_prompt or None,
                show_progress_bar=False,
            )
        else:  # pragma: no cover
            raise EmbeddingConfigurationError("Unsupported GME-Qwen2-VL model backend")
        normalized_rows: list[list[float]] = []
        for row in rows:
            normalized_rows.append([_to_float(value) for value in row])
        return normalized_rows


class Qwen3VLEmbeddingProvider:
    """基于本地 Qwen3-VL-Embedding 的多模态 embedding provider。"""

    def __init__(
        self,
        *,
        model: Any,
        model_name: str,
        device: str = "cuda",
        query_prompt: str = "",
        batch_size: int = 2,
    ) -> None:
        self.model = model
        self.model_name = model_name
        self.device = device
        self.query_prompt = query_prompt.strip()
        self.batch_size = max(int(batch_size), 1)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._encode([{"text": text} for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode(
            [{"text": text.strip()}],
            prompt=self.query_prompt or None,
        )[0]

    def embed_items(self, items: list[EmbeddingInput]) -> list[list[float]]:
        encoded_inputs = [self._item_to_model_input(item) for item in items]
        return self._encode(encoded_inputs)

    def _item_to_model_input(self, item: EmbeddingInput) -> dict[str, str]:
        payload: dict[str, str] = {}
        if item.text.strip():
            payload["text"] = item.text
        if item.modality in {"image", "figure", "chart"} and item.image_path.strip():
            payload["image"] = item.image_path
        if not payload:
            payload["text"] = ""
        return payload

    def _encode(
        self,
        inputs: list[dict[str, str]],
        *,
        prompt: str | None = None,
    ) -> list[list[float]]:
        if hasattr(self.model, "process"):
            rows = []
            for start in range(0, len(inputs), self.batch_size):
                batch = inputs[start:start + self.batch_size]
                encoded_inputs = []
                for item in batch:
                    encoded_inputs.append(
                        {
                            "text": item.get("text") or None,
                            "image": item.get("image") or None,
                            "instruction": prompt or None,
                        }
                    )
                batch_rows = self.model.process(encoded_inputs)
                rows.extend(batch_rows)
        elif hasattr(self.model, "encode"):
            kwargs: dict[str, Any] = {"convert_to_numpy": False}
            if prompt:
                kwargs["prompt"] = prompt
            rows = self.model.encode(inputs, **kwargs)
        else:  # pragma: no cover
            raise EmbeddingConfigurationError("Unsupported Qwen3-VL-Embedding model backend")
        normalized_rows: list[list[float]] = []
        for row in rows:
            normalized_rows.append([_to_float(value) for value in row])
        return normalized_rows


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
    provider_name = (source.get("ZHISHU_EMBEDDING_PROVIDER", "qwen3_vl_embedding") or "qwen3_vl_embedding").strip().lower()
    if provider_name == "gme_qwen2_vl":
        return _build_gme_qwen2_vl_provider(source)
    if provider_name in {"qwen3_vl", "qwen3_vl_embedding"}:
        return _build_qwen3_vl_provider(source)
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


def _build_gme_qwen2_vl_provider(source: dict[str, str] | os._Environ[str]) -> EmbeddingProvider:
    model_name = (
        source.get("ZHISHU_GME_MODEL_NAME")
        or source.get("ZHISHU_EMBEDDING_MODEL")
        or "Alibaba-NLP/gme-Qwen2-VL-2B-Instruct"
    ).strip()
    if not model_name:
        raise EmbeddingConfigurationError("Missing ZHISHU_GME_MODEL_NAME for GME-Qwen2-VL embeddings")
    _ensure_hf_module_cache(source)
    sentence_transformer_cls = _load_sentence_transformer()
    device = (source.get("ZHISHU_GME_DEVICE") or "cpu").strip() or "cpu"
    query_prompt = (source.get("ZHISHU_GME_QUERY_PROMPT") or "").strip()
    if os.path.isdir(model_name):
        model_dir = os.path.abspath(model_name)
        if model_dir not in sys.path:
            sys.path.insert(0, model_dir)
    try:
        model = _build_sentence_transformer_gme_model(
            sentence_transformer_cls=sentence_transformer_cls,
            model_name=model_name,
            device=device,
        )
        backend = "sentence_transformer"
    except TypeError as exc:
        if "cache_dir" not in str(exc):
            raise
        local_gme_cls = _load_local_gme_qwen2_vl_class(model_name)
        model = local_gme_cls(model_path=model_name, device=device)
        backend = "local_gme_qwen2_vl"
    return GMEQwen2VLEmbeddingProvider(
        model=model,
        model_name=model_name,
        device=device,
        query_prompt=query_prompt,
        backend=backend,
    )


def _build_qwen3_vl_provider(source: dict[str, str] | os._Environ[str]) -> EmbeddingProvider:
    model_name = (
        source.get("ZHISHU_QWEN3_VL_MODEL_NAME")
        or source.get("ZHISHU_EMBEDDING_MODEL")
        or "Qwen/Qwen3-VL-Embedding-2B"
    ).strip()
    if not model_name:
        raise EmbeddingConfigurationError("Missing ZHISHU_QWEN3_VL_MODEL_NAME for Qwen3-VL embeddings")
    if not os.path.isdir(model_name):
        raise EmbeddingConfigurationError(
            "Qwen3-VL-Embedding-2B is not available locally. "
            "Download the model first and set ZHISHU_QWEN3_VL_MODEL_NAME to the local directory."
        )
    _ensure_hf_module_cache(source)
    device = (source.get("ZHISHU_QWEN3_VL_DEVICE") or "cuda").strip() or "cuda"
    _validate_qwen3_vl_runtime(source, device=device)
    query_prompt = (source.get("ZHISHU_QWEN3_VL_QUERY_PROMPT") or "").strip()
    batch_size = int((source.get("ZHISHU_QWEN3_VL_BATCH_SIZE") or "2").strip() or "2")
    qwen3_embedder_cls = _load_qwen3_vl_embedder_class(model_name)
    model = qwen3_embedder_cls(model_name_or_path=model_name)
    return Qwen3VLEmbeddingProvider(
        model=model,
        model_name=model_name,
        device=device,
        query_prompt=query_prompt,
        batch_size=batch_size,
    )


def _load_sentence_transformer():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:  # pragma: no cover
        raise EmbeddingConfigurationError(
            "sentence-transformers is required for GME-Qwen2-VL embeddings"
        ) from exc
    return SentenceTransformer


def _build_sentence_transformer_gme_model(*, sentence_transformer_cls, model_name: str, device: str):
    return sentence_transformer_cls(model_name, trust_remote_code=True, device=device)


def _load_local_gme_qwen2_vl_class(model_dir: str):
    try:
        from gme_inference import GmeQwen2VL
    except ImportError as exc:  # pragma: no cover
        raise EmbeddingConfigurationError(
            f"Failed to import local GME-Qwen2-VL loader from {model_dir}"
        ) from exc
    return GmeQwen2VL


def _load_qwen3_vl_embedder_class(model_dir: str):
    if os.path.isdir(model_dir):
        scripts_dir = Path(model_dir) / "scripts"
        if not scripts_dir.exists():
            raise EmbeddingConfigurationError(
                f"Missing scripts directory for Qwen3-VL embedder in {model_dir}"
            )
        scripts_path = str(scripts_dir.resolve())
        if scripts_path not in sys.path:
            sys.path.insert(0, scripts_path)
    try:
        from qwen3_vl_embedding import Qwen3VLEmbedder
    except ImportError as exc:  # pragma: no cover
        raise EmbeddingConfigurationError(
            f"Failed to import Qwen3VLEmbedder from {model_dir}"
        ) from exc
    return Qwen3VLEmbedder


def _validate_qwen3_vl_runtime(
    source: dict[str, str] | os._Environ[str],
    *,
    device: str,
) -> None:
    normalized_device = device.strip().lower() or "cuda"
    if normalized_device not in {"cuda", "cpu"}:
        raise EmbeddingConfigurationError(
            f"Unsupported ZHISHU_QWEN3_VL_DEVICE '{device}'. Only 'cuda' and 'cpu' are supported."
        )
    if normalized_device != "cuda":
        return
    torch = _load_torch_module()
    if not getattr(torch.cuda, "is_available", lambda: False)():
        raise EmbeddingConfigurationError(
            "Qwen3-VL-Embedding-2B requires CUDA when ZHISHU_QWEN3_VL_DEVICE=cuda, "
            "but torch.cuda.is_available() is false."
        )


def _load_torch_module():
    try:
        import torch
    except ImportError as exc:  # pragma: no cover
        raise EmbeddingConfigurationError(
            "torch is required for Qwen3-VL-Embedding-2B runtime validation"
        ) from exc
    return torch


def _to_float(value: Any) -> float:
    if hasattr(value, "item"):
        return float(value.item())
    return float(value)


def _ensure_hf_module_cache(source: dict[str, str] | os._Environ[str]) -> None:
    hf_home = (source.get("HF_HOME") or "").strip()
    if not hf_home:
        hf_home = str(Path("/tmp/zhishu_hf_home").resolve())
        os.environ.setdefault("HF_HOME", hf_home)
    Path(hf_home).mkdir(parents=True, exist_ok=True)

    module_cache = (
        source.get("HF_MODULES_CACHE")
        or source.get("TRANSFORMERS_DYNAMIC_MODULE_PATH")
        or str(Path(hf_home) / "modules")
    ).strip()
    os.environ.setdefault("HF_MODULES_CACHE", module_cache)
    os.environ.setdefault("TRANSFORMERS_DYNAMIC_MODULE_PATH", module_cache)
    Path(module_cache).mkdir(parents=True, exist_ok=True)
