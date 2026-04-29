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
        path_bonus = 0.03 * max(len(candidate.get("section_path", [])), 0)
        child_bonus = 0.02 * max(len(candidate.get("source_child_ids", [])) - 1, 0)
        rerank_score = (
            float(candidate.get("score", 0.0) or 0.0)
            + query_match * 0.35
            + exact_bonus
            + child_bonus
            + path_bonus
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
