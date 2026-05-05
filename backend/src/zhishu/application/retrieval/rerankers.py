from __future__ import annotations

import json
import os
import re
from typing import Any, Protocol

from zhishu.application.retrieval.query_processing import rerank_candidates
from zhishu.infrastructure.llm.openai_provider import LLMConfigurationError, OpenAI


class Reranker(Protocol):
    def rerank(
        self,
        *,
        query: str,
        query_keywords: list[str],
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Return candidates ordered by rerank score."""


class RerankerConfigurationError(RuntimeError):
    """Raised when reranker config is invalid or unavailable."""


class HeuristicReranker:
    def rerank(
        self,
        *,
        query: str,
        query_keywords: list[str],
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        return rerank_candidates(query=query, query_keywords=query_keywords, candidates=candidates)


class LLMJudgeReranker:
    def __init__(
        self,
        *,
        client: Any,
        model: str,
        candidate_limit: int = 12,
        max_text_chars: int = 1400,
    ) -> None:
        self.client = client
        self.model = model
        self.candidate_limit = candidate_limit
        self.max_text_chars = max_text_chars

    def rerank(
        self,
        *,
        query: str,
        query_keywords: list[str],
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []

        ranked_candidates = sorted(
            candidates,
            key=lambda item: float(item.get("score", 0.0) or 0.0),
            reverse=True,
        )
        judge_candidates = _select_judge_candidates(ranked_candidates=ranked_candidates, limit=self.candidate_limit)
        response = self.client.chat.completions.create(
            model=self.model,
            messages=_judge_messages(
                query=query,
                query_keywords=query_keywords,
                candidates=judge_candidates,
                max_text_chars=self.max_text_chars,
            ),
            temperature=0,
        )
        content = str(response.choices[0].message.content or "").strip()
        ranking, parsed = _parse_judge_response(content)
        score_by_index = {
            int(item["index"]): float(item["score"])
            for item in parsed
            if isinstance(item, dict) and "index" in item and "score" in item
        }
        rank_by_index = {index: rank for rank, index in enumerate(ranking)} if ranking else {}

        reranked: list[dict[str, Any]] = []
        for index, candidate in enumerate(judge_candidates):
            payload = dict(candidate)
            judge_score = max(min(score_by_index.get(index, 0.0), 1.0), 0.0)
            payload["judge_score"] = judge_score
            payload["rerank_score"] = judge_score
            payload["judge_rank"] = rank_by_index.get(index)
            reranked.append(payload)

        selected_ids = {str(candidate.get("chunk_id") or "") for candidate in judge_candidates}
        leftovers = [
            candidate
            for candidate in ranked_candidates
            if str(candidate.get("chunk_id") or "") not in selected_ids
        ]
        for candidate in leftovers:
            payload = dict(candidate)
            payload["judge_score"] = None
            payload["rerank_score"] = float(payload.get("score", 0.0) or 0.0) * 0.001
            payload["judge_rank"] = None
            reranked.append(payload)

        reranked.sort(
            key=lambda item: (
                -(int(item.get("judge_rank")) if item.get("judge_rank") is not None else 10_000),
                float(item.get("rerank_score", 0.0) or 0.0),
                float(item.get("score", 0.0) or 0.0),
            ),
            reverse=True,
        )
        return reranked


def build_reranker_from_env(*, env: dict[str, str] | None = None) -> Reranker:
    source = env if env is not None else os.environ
    provider = (source.get("ZHISHU_RERANKER") or "auto").strip().lower()
    if provider == "auto":
        provider = "llm_judge" if _has_openai_credentials(source) else "heuristic"
    if provider == "heuristic":
        return HeuristicReranker()
    if provider != "llm_judge":
        raise RerankerConfigurationError(f"Unsupported ZHISHU_RERANKER '{provider}'")

    if OpenAI is None:
        raise RerankerConfigurationError("openai package is required for llm_judge reranker")

    api_key = (source.get("ZHISHU_OPENAI_API_KEY") or source.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        raise LLMConfigurationError("Missing OPENAI_API_KEY for llm_judge reranker")

    base_url = (
        source.get("ZHISHU_OPENAI_BASE_URL") or source.get("OPENAI_BASE_URL") or ""
    ).strip() or None
    model = (
        source.get("ZHISHU_RERANK_MODEL")
        or source.get("ZHISHU_LLM_MODEL")
        or source.get("OPENAI_MODEL")
        or "gpt-4o-mini"
    ).strip()
    candidate_limit = int(source.get("ZHISHU_RERANK_CANDIDATE_LIMIT") or 12)
    max_text_chars = int(source.get("ZHISHU_RERANK_MAX_TEXT_CHARS") or 1400)
    return LLMJudgeReranker(
        client=OpenAI(api_key=api_key, base_url=base_url),
        model=model,
        candidate_limit=max(candidate_limit, 1),
        max_text_chars=max(max_text_chars, 200),
    )


def _has_openai_credentials(source: dict[str, str]) -> bool:
    return bool((source.get("ZHISHU_OPENAI_API_KEY") or source.get("OPENAI_API_KEY") or "").strip())


def _judge_messages(
    *,
    query: str,
    query_keywords: list[str],
    candidates: list[dict[str, Any]],
    max_text_chars: int,
) -> list[dict[str, str]]:
    payload = []
    for index, candidate in enumerate(candidates):
        metadata = dict(candidate.get("metadata") or {})
        payload.append(
            {
                "index": index,
                "title": str(candidate.get("title") or ""),
                "section_path": list(candidate.get("section_path") or []),
                "section_role": _section_role(candidate),
                "modality": str(
                    candidate.get("modality")
                    or metadata.get("modality")
                    or metadata.get("doc_type")
                    or "text"
                ),
                "page_no": candidate.get("page_no"),
                "base_score": round(float(candidate.get("score", 0.0) or 0.0), 4),
                "text": _prepare_candidate_text(
                    candidate=candidate,
                    max_text_chars=max_text_chars,
                ),
            }
        )

    instructions = (
        "你正在为一个基于事实的问答系统对检索候选内容进行相关性重排序。\n\n"
        "任务：\n"
        "根据每个候选内容对用户查询的“直接回答程度”进行评分，分数范围为 0.0 到 1.0。\n\n"
        "评分原则：\n"
        "- 0.9-1.0：候选内容能够直接、明确回答查询，包含核心定义、问题、动机、瓶颈、限制或结论。\n"
        "- 0.7-0.89：候选内容与查询高度相关，但回答不够完整，或需要少量上下文补充。\n"
        "- 0.4-0.69：候选内容只提供部分相关信息，主要是背景、间接线索或局部细节。\n"
        "- 0.1-0.39：候选内容仅有关键词重合，但不能实际回答查询。\n"
        "- 0.0：候选内容与查询无关。\n\n"
        "特殊规则：\n"
        "1. 对于“X 是什么”“X 解决了什么问题”“为什么提出 X”“X 的动机是什么”这类定义型/问题定义型查询：\n"
        "   - 优先选择摘要、引言、背景、问题定义、方法动机等部分。\n"
        "   - 优先选择明确描述瓶颈、限制、挑战、现有方法不足或研究动机的内容块。\n"
        "   - 对主要包含实验指标、结果表格、性能对比、消融实验、训练细节、公式、致谢或实现参数的内容块降分，除非其中明确重述了 X 要解决的问题。\n"
        "2. 对于询问“结果如何”“性能如何”“对比如何”“表格/图中说明什么”的查询：\n"
        "   - 优先选择实际的表格、图表、图片块，或直接解释这些图表/表格结论的内容块。\n"
        "   - 仅提到图表/表格但没有提供其内容或结论的文本块应降分。\n"
        "3. 不要仅因为候选内容包含查询关键词就给高分。必须判断它是否真正回答了查询。\n"
        "4. 如果候选内容依赖缺失的上下文，例如只出现“this problem”“our method”但没有说明具体问题或方法，应降低评分。\n"
        "5. 必须为每个候选都返回一个分数，不允许漏项。\n"
        "6. 同一查询下，优先按“是否直接回答”排序，而不是按候选原始检索分数排序。\n\n"
        "你需要先自行判断 query_type，可选值为：problem_definition、media_evidence、result_comparison、general。\n"
        "然后基于你判断出的 query_type 进行排序和打分。\n\n"
        "输出要求：\n"
        "仅返回严格 JSON，不要包含解释、Markdown 或多余文本。\n\n"
        "输出格式：\n"
        "{\"query_type\":\"problem_definition\",\"ranking\":[0,1],\"scores\":[{\"index\":0,\"score\":0.91},{\"index\":1,\"score\":0.32}]}"
    )
    return [
        {"role": "system", "content": instructions},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "query": query,
                    "query_keywords": query_keywords,
                    "candidates": payload,
                },
                ensure_ascii=False,
            ),
        },
    ]


def _parse_judge_response(content: str) -> tuple[list[int], list[dict[str, Any]]]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RerankerConfigurationError(f"Invalid llm_judge response: {content[:200]}") from exc
    ranking = payload.get("ranking") or []
    scores = payload.get("scores")
    if not isinstance(scores, list):
        raise RerankerConfigurationError("llm_judge response missing scores list")
    normalized_ranking = [int(item) for item in ranking if isinstance(item, int)]
    return normalized_ranking, [item for item in scores if isinstance(item, dict)]


def _select_judge_candidates(
    *,
    ranked_candidates: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def extend(predicate) -> None:
        if len(selected) >= limit:
            return
        for candidate in ranked_candidates:
            chunk_id = str(candidate.get("chunk_id") or "")
            if not chunk_id or chunk_id in seen_ids:
                continue
            if not predicate(candidate):
                continue
            selected.append(candidate)
            seen_ids.add(chunk_id)
            if len(selected) >= limit:
                return

    extend(_is_definition_section_candidate)
    extend(_mentions_problem_motivation)
    extend(_is_media_candidate)
    extend(_mentions_results_or_comparison)
    extend(_mentions_figure_or_table_text)
    extend(_is_conclusion_candidate)
    extend(lambda candidate: _candidate_modality(candidate) == "text")
    extend(lambda _candidate: True)
    return selected[:limit]


def _prepare_candidate_text(*, candidate: dict[str, Any], max_text_chars: int) -> str:
    text = str(candidate.get("text") or candidate.get("snippet") or "")
    title = str(candidate.get("title") or "").strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    section_role = _section_role(candidate)
    cleaned: list[str] = []
    for line in lines:
        if title and line == title:
            continue
        if section_role == "abstract" and _looks_like_front_matter(line):
            continue
        cleaned.append(line)
    normalized = re.sub(r"\s+", " ", " ".join(cleaned)).strip()
    return normalized[:max_text_chars]


def _looks_like_front_matter(line: str) -> bool:
    lowered = line.lower()
    if lowered.startswith("http://") or lowered.startswith("https://"):
        return True
    if "@" in line:
        return True
    tokens = line.split()
    if len(tokens) <= 8 and sum(token[:1].isupper() for token in tokens) >= max(len(tokens) - 1, 1):
        return True
    return False


def _section_role(candidate: dict[str, Any]) -> str:
    joined = " ".join(str(item) for item in (candidate.get("section_path") or [])).lower()
    if "abstract" in joined:
        return "abstract"
    if "introduction" in joined or joined.startswith("1. introduction"):
        return "introduction"
    if any(token in joined for token in ("background", "motivation", "overview", "problem")):
        return "background"
    if "conclusion" in joined:
        return "conclusion"
    if any(token in joined for token in ("result", "results", "experiment", "ablation", "benchmark", "performance")):
        return "results"
    if any(token in joined for token in ("training", "implementation", "appendix", "references", "acknowledgements")):
        return "details"
    return "body"


def _candidate_modality(candidate: dict[str, Any]) -> str:
    metadata = dict(candidate.get("metadata") or {})
    return str(
        candidate.get("modality")
        or metadata.get("modality")
        or metadata.get("doc_type")
        or "text"
    ).lower()


def _is_media_candidate(candidate: dict[str, Any]) -> bool:
    return _candidate_modality(candidate) in {"image", "table", "figure", "chart"}


def _is_definition_section_candidate(candidate: dict[str, Any]) -> bool:
    return _section_role(candidate) in {"abstract", "introduction", "background"}


def _is_conclusion_candidate(candidate: dict[str, Any]) -> bool:
    return _section_role(candidate) == "conclusion"


def _mentions_problem_motivation(candidate: dict[str, Any]) -> bool:
    text = _prepare_candidate_text(candidate=candidate, max_text_chars=600).lower()
    markers = (
        "bottleneck",
        "latency",
        "limitation",
        "challenge",
        "impractical",
        "motivation",
        "sequential decoding",
        "speedup ceiling",
        "problem",
    )
    return any(marker in text for marker in markers)


def _mentions_figure_or_table_text(candidate: dict[str, Any]) -> bool:
    text = _prepare_candidate_text(candidate=candidate, max_text_chars=400).lower()
    return any(marker in text for marker in ("figure", "fig.", "table", "chart", "diagram"))


def _mentions_results_or_comparison(candidate: dict[str, Any]) -> bool:
    text = _prepare_candidate_text(candidate=candidate, max_text_chars=600).lower()
    markers = ("speedup", "improvement", "compare", "compared", "result", "benchmark", "eagle")
    return any(marker in text for marker in markers)
