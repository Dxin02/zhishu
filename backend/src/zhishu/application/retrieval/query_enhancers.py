from __future__ import annotations

import json
import os
from typing import Any, Protocol

from zhishu.infrastructure.llm.openai_provider import LLMConfigurationError, OpenAI


class QueryEnhancer(Protocol):
    def enhance(self, *, query: str) -> dict[str, Any]:
        """Return a rewritten retrieval query and optional metadata."""


class QueryEnhancerConfigurationError(RuntimeError):
    """Raised when query enhancer config is invalid."""


def query_enhancer_mode_from_env(*, env: dict[str, str] | None = None) -> str:
    source = env if env is not None else os.environ
    provider = (source.get("ZHISHU_QUERY_ENHANCER") or "auto").strip().lower()
    if provider == "auto":
        provider = "llm" if _has_openai_credentials(source) else "none"
    if provider in {"", "none", "off"}:
        return "passthrough"
    if provider == "llm":
        return "llm"
    return f"invalid:{provider}"


class PassthroughQueryEnhancer:
    def enhance(self, *, query: str) -> dict[str, Any]:
        normalized = " ".join((query or "").split()).strip() or query
        return {
            "original_query": query,
            "rewritten_query": normalized,
            "query_type": "general",
            "expansion_terms": [],
        }


class LLMQueryEnhancer:
    def __init__(self, *, client: Any, model: str) -> None:
        self.client = client
        self.model = model

    def enhance(self, *, query: str) -> dict[str, Any]:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=_enhancer_messages(query=query),
            temperature=0,
        )
        content = str(response.choices[0].message.content or "").strip()
        return _parse_enhancer_response(query=query, content=content)


def build_query_enhancer_from_env(*, env: dict[str, str] | None = None) -> QueryEnhancer:
    source = env if env is not None else os.environ
    provider = (source.get("ZHISHU_QUERY_ENHANCER") or "auto").strip().lower()
    if provider == "auto":
        provider = "llm" if _has_openai_credentials(source) else "none"
    if provider in {"", "none", "off"}:
        return PassthroughQueryEnhancer()
    if provider != "llm":
        raise QueryEnhancerConfigurationError(
            f"Unsupported ZHISHU_QUERY_ENHANCER '{provider}'"
        )

    if OpenAI is None:
        raise QueryEnhancerConfigurationError("openai package is required for llm query enhancer")

    api_key = (source.get("ZHISHU_OPENAI_API_KEY") or source.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        raise LLMConfigurationError("Missing OPENAI_API_KEY for llm query enhancer")

    base_url = (
        source.get("ZHISHU_OPENAI_BASE_URL") or source.get("OPENAI_BASE_URL") or ""
    ).strip() or None
    model = (
        source.get("ZHISHU_QUERY_ENHANCER_MODEL")
        or source.get("ZHISHU_LLM_MODEL")
        or source.get("OPENAI_MODEL")
        or "gpt-4o-mini"
    ).strip()
    return LLMQueryEnhancer(client=OpenAI(api_key=api_key, base_url=base_url), model=model)


def _has_openai_credentials(source: dict[str, str]) -> bool:
    return bool((source.get("ZHISHU_OPENAI_API_KEY") or source.get("OPENAI_API_KEY") or "").strip())


def _enhancer_messages(*, query: str) -> list[dict[str, str]]:
    instructions = (
        "你正在为一个基于事实的问答系统生成检索增强查询。\n\n"
        "任务：根据用户原始问题，输出一个最终可直接用于向量检索和关键词检索的 rewritten_query。\n\n"
        "要求：\n"
        "1. 保留用户原问题中的核心实体、方法名、数据集名、模型名、指标名。\n"
        "2. 如果原问题是代词、简称、追问式表达，补全成自包含的检索查询。\n"
        "3. 如果原问题是“X 解决什么问题/为什么提出 X/动机是什么”这类问题，改写为更明确的 bottleneck/limitation/motivation 查询。\n"
        "4. 如果原问题是图表/表格/结果对比类问题，明确保留 figure/table/chart/image、compare、speedup、benchmark 等检索信号。\n"
        "5. 不要虚构原问题中不存在的新事实。\n"
        "6. 输出 query_type，可选值：problem_definition、media_evidence、result_comparison、general。\n"
        "7. rewritten_query 必须是最终检索查询，不要依赖系统再做本地拼接、分类补全或额外启发式扩展。\n"
        "8. expansion_terms 只保留少量真正有帮助的补充词，不要堆砌同义词。\n\n"
        "仅返回严格 JSON。\n"
        "输出格式：\n"
        "{\"query_type\":\"problem_definition\",\"rewritten_query\":\"...\",\"expansion_terms\":[\"...\"]}"
    )
    return [
        {"role": "system", "content": instructions},
        {"role": "user", "content": json.dumps({"query": query}, ensure_ascii=False)},
    ]


def _parse_enhancer_response(*, query: str, content: str) -> dict[str, Any]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise QueryEnhancerConfigurationError(
            f"Invalid llm query enhancer response: {content[:200]}"
        ) from exc

    rewritten_query = " ".join(str(payload.get("rewritten_query") or "").split()).strip()
    if not rewritten_query:
        raise QueryEnhancerConfigurationError("llm query enhancer missing rewritten_query")

    query_type = str(payload.get("query_type") or "general").strip().lower() or "general"
    expansion_terms = payload.get("expansion_terms") or []
    if not isinstance(expansion_terms, list):
        expansion_terms = []
    return {
        "original_query": query,
        "rewritten_query": rewritten_query,
        "query_type": query_type,
        "expansion_terms": [str(item).strip() for item in expansion_terms if str(item).strip()],
    }
