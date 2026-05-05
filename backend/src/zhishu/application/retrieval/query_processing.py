from __future__ import annotations

import math
import re
from collections import OrderedDict
from typing import Any


ASCII_PATTERN = re.compile(r"[a-z0-9_]+", re.IGNORECASE)
CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]+")


def analyze_query(query: str) -> dict[str, Any]:
    normalized = " ".join(query.split()).strip()
    weighted_terms = _weighted_query_terms(normalized or query)
    keywords = [term["token"] for term in weighted_terms]
    return {
        "original_query": query,
        "rewritten_query": normalized or query,
        "keywords": keywords,
        "weighted_terms": weighted_terms,
        "analysis": {
            "normalized_length": len(normalized),
            "keyword_count": len(keywords),
        },
    }


def rerank_candidates(
    *,
    query: str,
    query_keywords: list[str],
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    reranked: list[dict[str, Any]] = []
    lowered_query = query.strip().lower()
    query_term_weights = {
        item["token"]: float(item["weight"])
        for item in _weighted_query_terms(query)
        if item.get("token")
    }
    for rank, candidate in enumerate(candidates):
        text = str(candidate.get("text", "") or "")
        lowered_text = text.lower()
        metadata = candidate.get("metadata", {})
        content_ltks = str(metadata.get("content_ltks", "") or "")
        content_sm_ltks = str(metadata.get("content_sm_ltks", "") or "")
        path_text = str(metadata.get("path_text", "") or "")
        query_match = weighted_token_overlap(
            query_term_weights=query_term_weights,
            content_tokens=content_ltks.split(),
            secondary_tokens=content_sm_ltks.split(),
            title=str(candidate.get("title", "") or ""),
            section_path=candidate.get("section_path", []),
            path_text=path_text,
            text=text,
        )
        keyword_hits = sum(1 for keyword in query_keywords if keyword and keyword in lowered_text)
        exact_bonus = 0.12 if lowered_query and lowered_query in lowered_text else 0.0
        path_bonus = _path_bonus(
            query=query,
            section_path=candidate.get("section_path", []),
        )
        child_bonus = 0.02 * max(len(candidate.get("source_child_ids", [])) - 1, 0)
        section_prior = _section_prior(
            query=query,
            section_path=candidate.get("section_path", []),
        )
        media_bonus = _media_bonus(
            query=query,
            text=text,
            section_path=candidate.get("section_path", []),
            metadata=metadata,
        )
        related_media_bonus = _related_media_bonus(candidate)
        structure_penalty = _structure_penalty(
            query=query,
            text=text,
            section_path=candidate.get("section_path", []),
        )
        rerank_score = (
            float(candidate.get("score", 0.0) or 0.0)
            + query_match * 0.35
            + exact_bonus
            + child_bonus
            + path_bonus
            + section_prior
            + media_bonus
            + related_media_bonus
            + structure_penalty
            + min(keyword_hits, 6) * 0.015
            - rank * 0.0001
        )
        payload = dict(candidate)
        payload["rerank_score"] = rerank_score
        payload["rerank_features"] = {
            "keyword_hits": keyword_hits,
            "query_match": round(query_match, 4),
            "exact_match_bonus": round(exact_bonus, 4),
            "path_bonus": round(path_bonus, 4),
            "child_bonus": round(child_bonus, 4),
            "section_prior": round(section_prior, 4),
            "media_bonus": round(media_bonus, 4),
            "related_media_bonus": round(related_media_bonus, 4),
            "structure_penalty": round(structure_penalty, 4),
        }
        reranked.append(payload)
    reranked.sort(
        key=lambda item: (
            float(item.get("rerank_score", 0.0) or 0.0),
            float(item.get("score", 0.0) or 0.0),
            math.log(len(str(item.get("text", "") or "")) + 1),
        ),
        reverse=True,
    )
    return reranked


def _query_tokens(text: str) -> list[str]:
    return [item["token"] for item in _weighted_query_terms(text)]


def weighted_token_overlap(
    *,
    query_term_weights: dict[str, float],
    content_tokens: list[str],
    secondary_tokens: list[str],
    title: str,
    section_path: list[str] | Any,
    path_text: str,
    text: str,
) -> float:
    if not query_term_weights:
        return 0.0

    coverage = 0.0
    total = 0.0
    content_token_set = {token for token in content_tokens if token}
    secondary_token_set = {token for token in secondary_tokens if token}
    title_tokens = set(_surface_tokens(title))
    path_tokens = set(_surface_tokens(path_text or " ".join(section_path or [])))
    text_tokens = set(_surface_tokens(text))

    for token, weight in query_term_weights.items():
        total += weight
        if token in title_tokens:
            coverage += weight * 1.25
            continue
        if token in path_tokens:
            coverage += weight * 1.15
            continue
        if token in content_token_set:
            coverage += weight
            continue
        if token in secondary_token_set:
            coverage += weight * 0.72
            continue
        if token in text_tokens:
            coverage += weight * 0.55

    return min(coverage / max(total, 1e-9), 1.5)


def _weighted_query_terms(text: str) -> list[dict[str, float | str]]:
    normalized = " ".join((text or "").split()).strip()
    if not normalized:
        return []

    ordered_weights: OrderedDict[str, float] = OrderedDict()
    ascii_terms = ASCII_PATTERN.findall(normalized.lower())
    for term in ascii_terms:
        _add_weight(ordered_weights, term, 1.2)
    for left, right in zip(ascii_terms, ascii_terms[1:], strict=False):
        _add_weight(ordered_weights, f"{left} {right}", 1.6)

    for segment in CJK_PATTERN.findall(normalized):
        segment = segment.strip()
        if not segment:
            continue
        _add_weight(ordered_weights, segment, 2.4)
        max_size = min(4, len(segment))
        for size in range(max_size, 1, -1):
            bonus = 1.8 if size >= 3 else 1.35
            for start in range(0, len(segment) - size + 1):
                _add_weight(ordered_weights, segment[start : start + size], bonus)
        for char in segment:
            _add_weight(ordered_weights, char, 0.45)

    return [
        {"token": token, "weight": round(weight, 4)}
        for token, weight in ordered_weights.items()
    ]


def _surface_tokens(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = list(ASCII_PATTERN.findall(lowered))
    for segment in CJK_PATTERN.findall(text or ""):
        if not segment:
            continue
        tokens.append(segment)
        for size in range(min(4, len(segment)), 0, -1):
            for start in range(0, len(segment) - size + 1):
                tokens.append(segment[start : start + size])
    return tokens


def _add_weight(target: OrderedDict[str, float], token: str, weight: float) -> None:
    token = token.strip()
    if not token:
        return
    target[token] = max(target.get(token, 0.0), weight)


def _section_prior(*, query: str, section_path: list[str] | Any) -> float:
    if not _is_explanatory_query(query):
        return 0.0
    joined = " ".join(str(item) for item in section_path or []).lower()
    if not joined:
        return 0.0

    bonus = 0.0
    if _is_problem_query(query):
        if any(token in joined for token in ("abstract", "introduction", "background", "motivation", "overview")):
            bonus += 0.24
        if "conclusion" in joined:
            bonus += 0.04
        if any(
            token in joined
            for token in ("experiment", "experiments", "ablation", "benchmark", "training", "results", "appendix")
        ):
            bonus -= 0.2
    elif any(token in joined for token in ("abstract", "introduction", "conclusion", "overview")):
        bonus += 0.14
    if any(token in joined for token in ("references", "acknowledgements", "appendix")):
        bonus -= 0.18
    if any(token in joined for token in ("experiments", "ablation", "benchmark")):
        bonus -= 0.12
    return bonus


def _path_bonus(*, query: str, section_path: list[str] | Any) -> float:
    depth = max(len(section_path or []), 0)
    bonus = 0.03 * min(depth, 3)
    if _is_explanatory_query(query) and depth > 4:
        bonus -= min(depth - 4, 4) * 0.05
    return bonus


def _structure_penalty(*, query: str, text: str, section_path: list[str] | Any) -> float:
    joined_path = " ".join(str(item) for item in section_path or []).lower()
    lowered_text = (text or "").lower()
    penalty = 0.0

    # 代码/安装/下载型块常常在解释类问题里被高频通用词误抬分，需要额外压制。
    setup_markers = (
        "pip install",
        "from ",
        "import ",
        "snapshot_download",
        "model_id",
        "cache_dir",
        "in [ ]",
        "# !",
    )
    setup_path_markers = (
        "下载",
        "安装",
        "权重",
        "embedding",
        "modelscope",
    )
    code_marker_hits = sum(marker in lowered_text for marker in setup_markers)
    path_marker_hits = sum(marker in joined_path for marker in setup_path_markers)

    if _is_explanatory_query(query):
        penalty -= code_marker_hits * 0.06
        penalty -= min(path_marker_hits, 3) * 0.05
    return penalty


def _media_bonus(
    *,
    query: str,
    text: str,
    section_path: list[str] | Any,
    metadata: dict[str, Any],
) -> float:
    if not _is_media_intent_query(query):
        return 0.0

    modality = str(
        metadata.get("modality")
        or metadata.get("doc_type")
        or metadata.get("media_block_type")
        or ""
    ).lower()
    asset_refs = metadata.get("asset_refs") or []
    joined_path = " ".join(str(item) for item in section_path or []).lower()
    lowered_text = (text or "").lower()

    bonus = 0.0
    is_media_chunk = modality in {"image", "table", "figure", "chart"} or bool(asset_refs)
    if is_media_chunk:
        bonus += 0.32
    if _query_targets_figure(query) and (
        modality in {"image", "figure", "chart"} or "figure" in joined_path
    ):
        bonus += 0.3
    if _query_targets_table(query) and modality == "table":
        bonus += 0.2
    if _query_targets_chart(query) and modality in {"image", "figure", "chart"}:
        bonus += 0.14
    if _query_targets_illustration(query) and is_media_chunk:
        bonus += 0.16
    if not is_media_chunk and any(
        marker in lowered_text for marker in ("figure ", "figure.", "figure:", "table ", "chart ")
    ):
        if _query_targets_figure(query) or _query_targets_table(query) or _query_targets_chart(query):
            bonus -= 1.0
        elif _is_explanatory_query(query):
            bonus -= 0.08
    return bonus


def _related_media_bonus(candidate: dict[str, Any]) -> float:
    hint = candidate.get("related_media_hint")
    if isinstance(hint, dict) and hint.get("from_chunk_id"):
        return 0.55
    return 0.0


def _is_problem_query(query: str) -> bool:
    lowered = (query or "").strip().lower()
    if not lowered:
        return False
    markers = (
        "what problem",
        "which problem",
        "what bottleneck",
        "solve",
        "solves",
    )
    if any(marker in lowered for marker in markers):
        return True
    return any(token in query for token in ("什么问题", "解决什么", "瓶颈", "痛点"))


def _is_explanatory_query(query: str) -> bool:
    lowered = (query or "").strip().lower()
    if not lowered:
        return False
    prefixes = (
        "what ",
        "how ",
        "why ",
        "what problem",
        "how does",
    )
    if lowered.startswith(prefixes):
        return True
    return any(token in query for token in ("什么", "为什么", "关系", "局限", "问题"))


def _is_media_intent_query(query: str) -> bool:
    lowered = (query or "").strip().lower()
    if not lowered:
        return False
    media_markers = (
        "figure",
        "fig.",
        "chart",
        "diagram",
        "table",
        "image",
        "illustrate",
        "illustrates",
        "shown in",
        "show me",
        "compare by",
    )
    if any(marker in lowered for marker in media_markers):
        return True
    return any(token in query for token in ("图", "图片", "图表", "表", "表格", "示意图", "展示"))


def _query_targets_figure(query: str) -> bool:
    lowered = (query or "").strip().lower()
    return "figure" in lowered or "fig." in lowered or any(token in query for token in ("图", "示意图"))


def _query_targets_table(query: str) -> bool:
    lowered = (query or "").strip().lower()
    return "table" in lowered or any(token in query for token in ("表", "表格"))


def _query_targets_chart(query: str) -> bool:
    lowered = (query or "").strip().lower()
    return "chart" in lowered or "diagram" in lowered or any(token in query for token in ("图表",))


def _query_targets_illustration(query: str) -> bool:
    lowered = (query or "").strip().lower()
    return any(marker in lowered for marker in ("illustrate", "illustrates", "show", "shows")) or any(
        token in query for token in ("展示", "说明", "示意")
    )
