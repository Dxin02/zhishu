from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import asdict
from typing import Any, Literal, Protocol

from zhishu.application.retrieval.query_processing import analyze_query
from zhishu.application.retrieval.query_enhancers import QueryEnhancer
from zhishu.application.retrieval.rerankers import HeuristicReranker, Reranker
from zhishu.domain.chunks import Chunk
from zhishu.infrastructure.embeddings import EmbeddingProvider
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import build_search_filter

RetrievalMode = Literal["lexical", "milvus", "auto"]
DEFAULT_SIMILARITY_THRESHOLD = 0.2
DEFAULT_VECTOR_SIMILARITY_WEIGHT = 0.3


class RetrievalVectorStore(Protocol):
    def search_dense(
        self,
        *,
        kb_id: str,
        query_vector: list[float],
        filter_expr: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """稠密向量召回。"""

    def search_sparse(
        self,
        *,
        kb_id: str,
        query_text: str,
        filter_expr: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """稀疏/BM25 召回。"""

    def hybrid_search(
        self,
        *,
        kb_id: str,
        query_vector: list[float],
        query_text: str,
        filter_expr: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """混合检索调试输出。"""


def preview_kb_retrieval(
    *,
    store: FileStore,
    kb_id: str,
    query: str,
    top_k: int = 5,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    retrieval_mode: RetrievalMode = "milvus",
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: RetrievalVectorStore | None = None,
    query_enhancer: QueryEnhancer | None = None,
    reranker: Reranker | None = None,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    """retrieve-preview 调试入口。"""
    enhancement = query_enhancer.enhance(query=query) if query_enhancer is not None else None
    effective_query = _effective_query(query=query, enhancement=enhancement)
    query_analysis = analyze_query(effective_query)
    if enhancement:
        query_analysis["original_query"] = query
        query_analysis["rewritten_query"] = effective_query
        query_analysis["llm_rewritten_query"] = enhancement.get("rewritten_query", query)
        query_analysis["query_type"] = enhancement.get("query_type", "general")
        query_analysis["expansion_terms"] = list(enhancement.get("expansion_terms") or [])
    normalized_tags = _normalize_list(tags)
    normalized_source_ids = _normalize_list(source_ids)
    effective_top_k = max(top_k, 1)
    if retrieval_mode == "milvus":
        if embedding_provider is None or vector_store is None:
            raise RuntimeError("Milvus retrieval requires embedding_provider and vector_store")
        return _preview_milvus_retrieval(
            store=store,
            kb_id=kb_id,
            query=query,
            query_analysis=query_analysis,
            top_k=effective_top_k,
            tags=normalized_tags,
            source_ids=normalized_source_ids,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
            reranker=reranker,
        )

    return _preview_lexical_retrieval(
        store=store,
        kb_id=kb_id,
        query=query,
        query_analysis=query_analysis,
        top_k=effective_top_k,
        tags=normalized_tags,
        source_ids=normalized_source_ids,
        requested_mode=retrieval_mode,
        fallback_reason=fallback_reason,
        reranker=reranker,
    )


def preview_space_retrieval(
    *,
    store: FileStore,
    space_id: str,
    kb_ids: list[str] | None,
    query: str,
    top_k: int = 5,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    retrieval_mode: RetrievalMode = "milvus",
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: RetrievalVectorStore | None = None,
    query_enhancer: QueryEnhancer | None = None,
    reranker: Reranker | None = None,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    normalized_kb_ids = _resolve_space_kb_ids(store=store, space_id=space_id, kb_ids=kb_ids)
    if not normalized_kb_ids:
        return {
            "query": query,
            "rewritten_query": query,
            "query_analysis": analyze_query(query),
            "filters": {
                "space_id": space_id,
                "kb_ids": [],
                "tags": _normalize_list(tags),
                "source_ids": _normalize_list(source_ids),
            },
            "dense_hits": [],
            "sparse_hits": [],
            "hybrid_hits": [],
            "reranked_hits": [],
            "index": {
                "mode": "empty_space_preview",
                "requested_mode": retrieval_mode,
                "indexed_source_count": 0,
                "indexed_chunk_count": 0,
            },
        }

    per_kb_payloads = [
        preview_kb_retrieval(
            store=store,
            kb_id=kb_id,
            query=query,
            top_k=top_k,
            tags=tags,
            source_ids=source_ids,
            retrieval_mode=retrieval_mode,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
            query_enhancer=query_enhancer,
            reranker=reranker,
            fallback_reason=fallback_reason,
        )
        for kb_id in normalized_kb_ids
    ]
    query_analysis = per_kb_payloads[0]["query_analysis"]
    dense_hits = _merge_ranked_hits(per_kb_payloads, "dense_hits", top_k=top_k)
    sparse_hits = _merge_ranked_hits(per_kb_payloads, "sparse_hits", top_k=top_k)
    reranked_hits = _merge_ranked_hits(per_kb_payloads, "reranked_hits", top_k=top_k)
    hybrid_hits = _merge_ranked_hits(per_kb_payloads, "hybrid_hits", top_k=top_k)
    index_modes = [str(payload.get("index", {}).get("mode", "")) for payload in per_kb_payloads]

    return {
        "query": query,
        "rewritten_query": str(query_analysis.get("rewritten_query", query) or query),
        "query_analysis": query_analysis,
        "filters": {
            "space_id": space_id,
            "kb_ids": normalized_kb_ids,
            "tags": _normalize_list(tags),
            "source_ids": _normalize_list(source_ids),
        },
        "dense_hits": dense_hits,
        "sparse_hits": sparse_hits,
        "hybrid_hits": hybrid_hits,
        "reranked_hits": reranked_hits,
        "index": {
            "mode": index_modes[0] if len(set(index_modes)) == 1 else "mixed_space_preview",
            "requested_mode": retrieval_mode,
            "indexed_source_count": sum(
                int(payload.get("index", {}).get("indexed_source_count", 0) or 0)
                for payload in per_kb_payloads
            ),
            "indexed_chunk_count": sum(
                int(payload.get("index", {}).get("indexed_chunk_count", 0) or 0)
                for payload in per_kb_payloads
            ),
            "kb_ids": normalized_kb_ids,
            "kb_debug": [
                {
                    "kb_id": kb_id,
                    "mode": payload.get("index", {}).get("mode"),
                    "indexed_source_count": payload.get("index", {}).get("indexed_source_count"),
                    "indexed_chunk_count": payload.get("index", {}).get("indexed_chunk_count"),
                }
                for kb_id, payload in zip(normalized_kb_ids, per_kb_payloads, strict=True)
            ],
        },
    }


def _preview_lexical_retrieval(
    *,
    store: FileStore,
    kb_id: str,
    query: str,
    query_analysis: dict[str, Any],
    top_k: int,
    tags: list[str],
    source_ids: list[str],
    requested_mode: RetrievalMode,
    fallback_reason: str | None,
    reranker: Reranker | None,
) -> dict[str, Any]:
    active_reranker = reranker or HeuristicReranker()
    candidate_sources = []
    for source in store.list_sources(kb_id=kb_id):
        if source_ids and source.source_id not in source_ids:
            continue
        if tags and not set(source.tags).intersection(tags):
            continue
        candidate_sources.append(source)

    chunks: list[Chunk] = []
    for source in candidate_sources:
        chunks.extend(_searchable_chunks(store.get_chunks(source.source_id)))

    sparse_hits = [
        _preview_hit(chunk=chunk, score=score, explanation="本地 lexical 预览按查询词重叠度排序。")
        for chunk in chunks
        if (score := _lexical_score(query=query_analysis["rewritten_query"], chunk=chunk)) > 0
    ]
    sparse_hits = _expand_related_media_hits(
        query=str(query_analysis.get("rewritten_query", query) or query),
        candidates=sparse_hits,
        all_chunks=chunks,
    )
    sparse_hits.sort(key=lambda item: item["score"], reverse=True)
    sparse_hits = active_reranker.rerank(
        query=str(query_analysis.get("rewritten_query", query) or query),
        query_keywords=list(query_analysis.get("keywords") or _query_tokens(str(query_analysis.get("rewritten_query", query) or query))),
        candidates=sparse_hits,
    )[:top_k]

    index: dict[str, Any] = {
        "mode": "local_lexical_preview",
        "requested_mode": requested_mode,
        "indexed_source_count": len(candidate_sources),
        "indexed_chunk_count": len(chunks),
    }
    if fallback_reason:
        index["fallback_reason"] = fallback_reason
        index["debug"] = "Milvus retrieval unavailable; used local lexical fallback."

    return _base_response(
        query=query,
        query_analysis=query_analysis,
        kb_id=kb_id,
        tags=tags,
        source_ids=source_ids,
        dense_hits=[],
        sparse_hits=sparse_hits,
        reranked_hits=sparse_hits,
        index=index,
    )


def _preview_milvus_retrieval(
    *,
    store: FileStore,
    kb_id: str,
    query: str,
    query_analysis: dict[str, Any],
    top_k: int,
    tags: list[str],
    source_ids: list[str],
    embedding_provider: EmbeddingProvider,
    vector_store: RetrievalVectorStore,
    reranker: Reranker | None,
) -> dict[str, Any]:
    active_reranker = reranker or HeuristicReranker()
    rewritten_query = str(query_analysis.get("rewritten_query", query) or query)
    query_tokens = list(query_analysis.get("keywords") or _query_tokens(rewritten_query))
    query_vector = embedding_provider.embed_query(rewritten_query)
    candidate_sources = _filtered_sources(
        store=store,
        kb_id=kb_id,
        tags=tags,
        source_ids=source_ids,
    )
    candidate_space_ids = {
        source.space_id for source in candidate_sources if source.space_id
    }
    filter_expr = build_search_filter(
        kb_id=kb_id,
        space_id=next(iter(candidate_space_ids)) if len(candidate_space_ids) == 1 else None,
        tags=tags,
        source_ids=source_ids,
    )
    candidate_chunks = _filtered_chunks(
        store=store,
        kb_id=kb_id,
        tags=tags,
        source_ids=source_ids,
    )
    chunk_by_id = {chunk.chunk_id: chunk for chunk in candidate_chunks}
    parent_by_id = _parent_chunks_by_id(
        store=store,
        kb_id=kb_id,
        tags=tags,
        source_ids=source_ids,
    )

    search_limit = max(top_k * 4, 20)
    dense_raw = vector_store.search_dense(
        kb_id=kb_id,
        query_vector=query_vector,
        filter_expr=filter_expr,
        top_k=search_limit,
    )
    sparse_raw = vector_store.search_sparse(
        kb_id=kb_id,
        query_text=rewritten_query,
        filter_expr=filter_expr,
        top_k=search_limit,
    )
    hybrid_raw = vector_store.hybrid_search(
        kb_id=kb_id,
        query_vector=query_vector,
        query_text=rewritten_query,
        filter_expr=filter_expr,
        top_k=search_limit,
    )

    dense_candidates = [
        _row_candidate(
            row=hit,
            fallback_chunk=chunk_by_id.get(str(hit.get("chunk_id") or hit.get("id") or "")),
            score=float(hit.get("score", 0.0) or 0.0),
            term_similarity=0.0,
            vector_similarity=float(hit.get("score", 0.0) or 0.0),
            default_kb_id=kb_id,
        )
        for hit in dense_raw
    ]
    dense_candidates = [
        candidate
        for candidate in dense_candidates
        if candidate.get("chunk_id") in chunk_by_id and _is_primary_retrieval_payload(candidate)
    ]
    dense_by_id = {candidate["chunk_id"]: candidate for candidate in dense_candidates}
    sparse_candidates = _build_local_sparse_candidates(
        query_tokens=query_tokens,
        chunks=candidate_chunks,
        dense_by_id=dense_by_id,
    )
    sparse_by_id = {candidate["chunk_id"]: candidate for candidate in sparse_candidates}
    fused_candidates = _build_fused_candidates(
        dense_by_id=dense_by_id,
        sparse_by_id=sparse_by_id,
        vector_similarity_weight=DEFAULT_VECTOR_SIMILARITY_WEIGHT,
    )

    dense_candidates.sort(key=lambda item: item["vector_similarity"], reverse=True)
    sparse_candidates.sort(key=lambda item: item["term_similarity"], reverse=True)
    fused_candidates.sort(key=lambda item: item["score"], reverse=True)

    filtered_candidates = [
        candidate
        for candidate in fused_candidates
        if float(candidate.get("score", 0.0) or 0.0) >= DEFAULT_SIMILARITY_THRESHOLD
    ]
    filtered_candidates = _expand_related_media_hits(
        query=rewritten_query,
        candidates=filtered_candidates,
        all_chunks=candidate_chunks,
    )
    reranked_candidates = active_reranker.rerank(
        query=rewritten_query,
        query_keywords=query_tokens,
        candidates=filtered_candidates,
    )
    page_candidates = reranked_candidates[:top_k]
    expanded_candidates = _expand_parent_hits(page_candidates, parent_by_id=parent_by_id)
    reranked_candidates = expanded_candidates[:top_k]

    dense_hits = [
        _milvus_hit(hit=hit, explanation="dense_hits 表示 Milvus 稠密向量候选。")
        for hit in dense_candidates[:top_k]
    ]
    sparse_hits = [
        _milvus_hit(hit=hit, explanation="sparse_hits 表示本地 BM25 风格 sparse 候选。")
        for hit in sparse_candidates[:top_k]
    ]
    reranked_hits = [
        _milvus_hit(
            hit=hit,
            explanation="hybrid_hits / reranked_hits 表示 dense+sparse 融合后再做 parent-child expansion 的主排序。",
        )
        for hit in reranked_candidates
    ]

    return _base_response(
        query=query,
        query_analysis=query_analysis,
        kb_id=kb_id,
        tags=tags,
        source_ids=source_ids,
        dense_hits=dense_hits,
        sparse_hits=sparse_hits,
        hybrid_hits=reranked_hits,
        reranked_hits=reranked_hits,
        index={
            "mode": "milvus",
            "requested_mode": "milvus",
            "indexed_source_count": len(candidate_sources),
            "indexed_chunk_count": len(candidate_chunks),
            "filter_expr": filter_expr,
            "dense_hit_count": len(dense_hits),
            "sparse_hit_count": len(sparse_hits),
            "reranked_hit_count": len(reranked_hits),
            "debug": {
                "query_tokens": query_tokens,
                "similarity_threshold": DEFAULT_SIMILARITY_THRESHOLD,
                "vector_similarity_weight": DEFAULT_VECTOR_SIMILARITY_WEIGHT,
                "dense_raw_hits": _public_payloads(dense_raw[:20]),
                "sparse_raw_hits": _public_payloads(sparse_raw[:20]),
                "hybrid_raw_hits": _public_payloads(hybrid_raw[:20]),
                "milvus_dense_candidates": _public_payloads(dense_candidates[:20]),
                "sparse_candidates": _public_payloads(sparse_candidates[:20]),
                "fused_candidates": _public_payloads(fused_candidates[:20]),
                "filtered_candidates": _public_payloads(filtered_candidates[:20]),
                "reranked_candidates": _public_payloads(reranked_candidates[:20]),
                "page_candidates": _public_payloads(page_candidates[:20]),
                "parent_child_expansions": [
                    {
                        "chunk_id": item.get("chunk_id", ""),
                        "source_child_ids": item.get("source_child_ids", []),
                        "expanded": bool(item.get("expanded_from_children")),
                    }
                    for item in expanded_candidates
                ],
            },
        },
    )


def _base_response(
    *,
    query: str,
    query_analysis: dict[str, Any],
    kb_id: str,
    tags: list[str],
    source_ids: list[str],
    dense_hits: list[dict[str, Any]],
    sparse_hits: list[dict[str, Any]],
    hybrid_hits: list[dict[str, Any]] | None = None,
    reranked_hits: list[dict[str, Any]],
    index: dict[str, Any],
) -> dict[str, Any]:
    return {
        "query": query,
        "rewritten_query": str(query_analysis.get("rewritten_query", query) or query),
        "query_analysis": query_analysis,
        "filters": {
            "kb_id": kb_id,
            "tags": tags,
            "source_ids": source_ids,
        },
        "dense_hits": dense_hits,
        "sparse_hits": sparse_hits,
        "hybrid_hits": hybrid_hits if hybrid_hits is not None else reranked_hits,
        "reranked_hits": reranked_hits,
        "index": index,
    }


def _normalize_list(values: list[str] | None) -> list[str]:
    return [value.strip() for value in values or [] if value.strip()]


def _effective_query(*, query: str, enhancement: dict[str, Any] | None) -> str:
    if not enhancement:
        return query
    original = " ".join((query or "").split()).strip() or query
    rewritten = " ".join(str(enhancement.get("rewritten_query") or "").split()).strip()
    return rewritten or original


def _resolve_space_kb_ids(
    *,
    store: FileStore,
    space_id: str,
    kb_ids: list[str] | None,
) -> list[str]:
    requested_ids = _normalize_list(kb_ids)
    space_kb_ids = {kb.kb_id for kb in store.list_kbs(space_id=space_id)}
    if requested_ids:
        return [kb_id for kb_id in requested_ids if kb_id in space_kb_ids]
    return sorted(space_kb_ids)


def _merge_ranked_hits(
    payloads: list[dict[str, Any]],
    field: str,
    *,
    top_k: int,
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for payload in payloads:
        hits = payload.get(field)
        if isinstance(hits, list):
            merged.extend(hits)
    merged.sort(key=_hit_sort_key, reverse=True)
    return merged[:top_k]


def _hit_sort_key(hit: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(hit.get("rerank_score", hit.get("score", 0.0)) or 0.0),
        float(hit.get("score", 0.0) or 0.0),
        float(hit.get("vector_similarity", 0.0) or 0.0),
    )


def _filtered_chunks(
    *,
    store: FileStore,
    kb_id: str,
    tags: list[str],
    source_ids: list[str],
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for source in store.list_sources(kb_id=kb_id):
        if source_ids and source.source_id not in source_ids:
            continue
        if tags and not set(source.tags).intersection(tags):
            continue
        chunks.extend(
            chunk
            for chunk in _searchable_chunks(store.get_chunks(source.source_id))
            if _is_primary_retrieval_chunk(chunk)
        )
    return chunks


def _parent_chunks_by_id(
    *,
    store: FileStore,
    kb_id: str,
    tags: list[str],
    source_ids: list[str],
) -> dict[str, Chunk]:
    parents: dict[str, Chunk] = {}
    for source in store.list_sources(kb_id=kb_id):
        if source_ids and source.source_id not in source_ids:
            continue
        if tags and not set(source.tags).intersection(tags):
            continue
        for chunk in store.get_chunks(source.source_id):
            if int(chunk.available_int) == 0:
                parents[chunk.chunk_id] = chunk
    return parents


def _searchable_chunks(chunks: list[Chunk]) -> list[Chunk]:
    return [chunk for chunk in chunks if int(chunk.available_int) == 1]


def _is_primary_retrieval_chunk(chunk: Chunk) -> bool:
    return True


def _is_primary_retrieval_payload(payload: dict[str, Any]) -> bool:
    return True


def _filtered_sources(
    *,
    store: FileStore,
    kb_id: str,
    tags: list[str],
    source_ids: list[str],
):
    sources = []
    for source in store.list_sources(kb_id=kb_id):
        if source_ids and source.source_id not in source_ids:
            continue
        if tags and not set(source.tags).intersection(tags):
            continue
        sources.append(source)
    return sources


def _query_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    lowered = text.lower()
    tokens.extend(re.findall(r"[a-z0-9_]+", lowered))
    for segment in re.findall(r"[\u4e00-\u9fff]+", text):
        for size in range(1, min(4, len(segment)) + 1):
            for start in range(0, len(segment) - size + 1):
                tokens.append(segment[start : start + size])
    unique: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token in seen:
            continue
        seen.add(token)
        unique.append(token)
    return unique


def _chunk_tokens(chunk: Chunk) -> list[str]:
    ltks = str(chunk.metadata.get("content_ltks", "") or "").strip()
    if ltks:
        return [token for token in ltks.split() if token]
    return _tokenize(
        " ".join(part for part in [chunk.title, " > ".join(chunk.section_path), chunk.text] if part)
    )


def _candidate_payload(
    *,
    chunk: Chunk,
    score: float,
    term_similarity: float,
    vector_similarity: float,
) -> dict[str, Any]:
    payload = asdict(chunk)
    payload["score"] = float(score)
    payload["similarity"] = float(score)
    payload["term_similarity"] = float(term_similarity)
    payload["vector_similarity"] = float(vector_similarity)
    payload["snippet"] = chunk.text[:220]
    payload["modality"] = str(
        payload.get("metadata", {}).get("modality")
        or payload.get("metadata", {}).get("doc_type")
        or "text"
    )
    return payload


def _row_candidate(
    *,
    row: dict[str, Any],
    fallback_chunk: Chunk | None,
    score: float,
    term_similarity: float,
    vector_similarity: float,
    default_kb_id: str,
) -> dict[str, Any]:
    payload = _row_to_payload(
        row=row,
        fallback_chunk=fallback_chunk,
        default_kb_id=default_kb_id,
    )
    payload["score"] = float(score)
    payload["similarity"] = float(score)
    payload["term_similarity"] = float(term_similarity)
    payload["vector_similarity"] = float(vector_similarity)
    payload["snippet"] = str(payload.get("text") or "")[:220]
    payload["modality"] = str(
        payload.get("metadata", {}).get("modality")
        or payload.get("metadata", {}).get("doc_type")
        or row.get("modality")
        or "text"
    )
    return payload


def _row_to_payload(
    *,
    row: dict[str, Any],
    fallback_chunk: Chunk | None,
    default_kb_id: str,
) -> dict[str, Any]:
    metadata = row.get("metadata")
    if isinstance(metadata, dict):
        normalized_metadata = dict(metadata)
    elif fallback_chunk is not None:
        normalized_metadata = dict(fallback_chunk.metadata)
    else:
        normalized_metadata = {}

    section_path = row.get("section_path")
    if not isinstance(section_path, list):
        section_path = list(fallback_chunk.section_path) if fallback_chunk is not None else []
    block_ids = row.get("block_ids")
    if not isinstance(block_ids, list):
        block_ids = list(fallback_chunk.block_ids) if fallback_chunk is not None else []
    tags = row.get("tags")
    if not isinstance(tags, list):
        tags = list(fallback_chunk.tags) if fallback_chunk is not None else []

    text = str(
        row.get("text")
        or row.get("content")
        or (fallback_chunk.text if fallback_chunk is not None else "")
    )
    title = str(row.get("title") or (fallback_chunk.title if fallback_chunk is not None else ""))
    mom_id = str(
        row.get("mom_id")
        or (fallback_chunk.mom_id if fallback_chunk is not None else "")
        or normalized_metadata.get("mom_id", "")
    )
    return {
        "chunk_id": str(
            row.get("chunk_id")
            or row.get("id")
            or (fallback_chunk.chunk_id if fallback_chunk is not None else "")
        ),
        "source_id": str(
            row.get("source_id") or (fallback_chunk.source_id if fallback_chunk is not None else "")
        ),
        "topic_id": str(
            row.get("topic_id")
            or row.get("kb_id")
            or (fallback_chunk.topic_id if fallback_chunk is not None else default_kb_id)
        ),
        "kb_id": str(
            row.get("kb_id")
            or row.get("topic_id")
            or (fallback_chunk.kb_id if fallback_chunk is not None else default_kb_id)
        ),
        "space_id": str(
            row.get("space_id")
            or (fallback_chunk.space_id if fallback_chunk is not None else "")
        ),
        "text": text,
        "title": title,
        "section_path": section_path,
        "block_ids": block_ids,
        "page_no": int(
            row.get(
                "page_no",
                fallback_chunk.page_no
                if fallback_chunk is not None and fallback_chunk.page_no is not None
                else -1,
            )
        ),
        "tags": tags,
        "citation_anchor": str(
            row.get("citation_anchor")
            or (fallback_chunk.citation_anchor if fallback_chunk is not None else "")
        ),
        "available_int": int(
            row.get(
                "available_int",
                fallback_chunk.available_int if fallback_chunk is not None else 1,
            )
        ),
        "mom_id": mom_id,
        "modality": str(
            row.get("modality")
            or normalized_metadata.get("modality")
            or normalized_metadata.get("doc_type")
            or "text"
        ),
        "metadata": normalized_metadata,
    }


def _build_local_sparse_candidates(
    *,
    query_tokens: list[str],
    chunks: list[Chunk],
    dense_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    tokenized_chunks = {chunk.chunk_id: _chunk_tokens(chunk) for chunk in chunks}
    document_frequency: Counter[str] = Counter()
    for tokens in tokenized_chunks.values():
        document_frequency.update(set(tokens))
    average_length = (
        sum(len(tokens) for tokens in tokenized_chunks.values()) / len(tokenized_chunks)
        if tokenized_chunks
        else 1.0
    )
    idf = {
        token: math.log(1 + (len(tokenized_chunks) - freq + 0.5) / (freq + 0.5))
        for token, freq in document_frequency.items()
    }

    candidates: list[dict[str, Any]] = []
    for chunk in chunks:
        chunk_tokens = tokenized_chunks.get(chunk.chunk_id, [])
        term_similarity = _bm25_score(
            query_tokens=query_tokens,
            chunk_tokens=chunk_tokens,
            idf=idf,
            average_length=average_length,
        )
        if term_similarity <= 0:
            continue
        vector_similarity = float(
            dense_by_id.get(chunk.chunk_id, {}).get("vector_similarity", 0.0) or 0.0
        )
        candidates.append(
            _candidate_payload(
                chunk=chunk,
                score=term_similarity,
                term_similarity=term_similarity,
                vector_similarity=vector_similarity,
            )
        )
    return candidates


def _build_fused_candidates(
    *,
    dense_by_id: dict[str, dict[str, Any]],
    sparse_by_id: dict[str, dict[str, Any]],
    vector_similarity_weight: float,
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    candidate_ids = set(dense_by_id.keys()) | set(sparse_by_id.keys())
    for chunk_id in candidate_ids:
        sparse = sparse_by_id.get(chunk_id)
        dense = dense_by_id.get(chunk_id)
        base = dict(sparse or dense or {})
        if not base:
            continue
        term_similarity = float(sparse.get("term_similarity", 0.0) or 0.0) if sparse else 0.0
        vector_similarity = 0.0
        if dense is not None:
            vector_similarity = float(dense.get("vector_similarity", 0.0) or 0.0)
        elif sparse is not None:
            vector_similarity = float(sparse.get("vector_similarity", 0.0) or 0.0)
        score = (
            term_similarity * (1.0 - vector_similarity_weight)
            + vector_similarity * vector_similarity_weight
        )
        base["score"] = float(score)
        base["similarity"] = float(score)
        base["term_similarity"] = float(term_similarity)
        base["vector_similarity"] = float(vector_similarity)
        candidates.append(base)
    return candidates


def _expand_related_media_hits(
    *,
    query: str,
    candidates: list[dict[str, Any]],
    all_chunks: list[Chunk],
) -> list[dict[str, Any]]:
    if not _is_media_intent_query(query):
        return candidates

    chunk_by_id = {chunk.chunk_id: chunk for chunk in all_chunks}
    seen_ids = {str(candidate.get("chunk_id") or "") for candidate in candidates}
    expanded = list(candidates)

    for candidate in candidates:
        if not _candidate_mentions_media_anchor(candidate):
            continue
        source_id = str(candidate.get("source_id") or "")
        page_no = int(candidate.get("page_no", -1) or -1)
        base_score = float(candidate.get("score", 0.0) or 0.0)
        for chunk in all_chunks:
            if chunk.chunk_id in seen_ids:
                continue
            if chunk.source_id != source_id:
                continue
            if not _is_media_chunk(chunk):
                continue
            if page_no >= 0 and chunk.page_no is not None and abs(int(chunk.page_no) - page_no) > 1:
                continue
            payload = _candidate_payload(
                chunk=chunk,
                score=max(base_score - 0.04, 0.0),
                term_similarity=max(float(candidate.get("term_similarity", 0.0) or 0.0) * 0.8, 0.0),
                vector_similarity=max(float(candidate.get("vector_similarity", 0.0) or 0.0), 0.0),
            )
            payload["metadata"] = dict(chunk_by_id[chunk.chunk_id].metadata)
            payload["related_media_hint"] = {
                "from_chunk_id": str(candidate.get("chunk_id") or ""),
                "from_page_no": page_no,
            }
            expanded.append(payload)
            seen_ids.add(chunk.chunk_id)
    return expanded


def _is_media_intent_query(query: str) -> bool:
    lowered = (query or "").strip().lower()
    if not lowered:
        return False
    markers = (
        "figure",
        "fig.",
        "chart",
        "diagram",
        "table",
        "image",
        "illustrate",
        "illustrates",
        "show me",
        "shown in",
    )
    if any(marker in lowered for marker in markers):
        return True
    return any(token in query for token in ("图", "图片", "图表", "表", "表格", "示意图", "展示"))


def _candidate_mentions_media_anchor(candidate: dict[str, Any]) -> bool:
    text = str(candidate.get("text") or candidate.get("snippet") or "").lower()
    return any(marker in text for marker in ("figure ", "figure.", "figure:", "fig.", "table ", "chart "))


def _is_media_chunk(chunk: Chunk) -> bool:
    doc_type = str(chunk.metadata.get("doc_type") or chunk.metadata.get("modality") or "").lower()
    return doc_type in {"image", "table", "figure", "chart"} or bool(chunk.metadata.get("asset_refs"))


def _bm25_score(
    *,
    query_tokens: list[str],
    chunk_tokens: list[str],
    idf: dict[str, float],
    average_length: float,
) -> float:
    if not chunk_tokens:
        return 0.0
    tf = Counter(chunk_tokens)
    doc_length = len(chunk_tokens)
    raw = 0.0
    k1 = 1.5
    b = 0.75
    for token in query_tokens:
        freq = tf.get(token, 0)
        if freq <= 0:
            continue
        denom = freq + k1 * (1 - b + b * doc_length / max(average_length, 1e-9))
        raw += float(idf.get(token, 0.0)) * freq * (k1 + 1) / max(denom, 1e-9)
    return raw / (raw + 1.0) if raw > 0 else 0.0


def _expand_parent_hits(
    candidates: list[dict[str, Any]],
    *,
    parent_by_id: dict[str, Chunk],
) -> list[dict[str, Any]]:
    expanded: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        parent_text = str(candidate.get("metadata", {}).get("mom_with_weight", "") or "")
        parent_id = str(
            candidate.get("mom_id")
            or candidate.get("metadata", {}).get("mom_id", "")
            or ""
        )
        if not parent_text and not parent_id:
            payload = dict(candidate)
            payload["source_child_ids"] = [candidate["chunk_id"]]
            expanded.append(payload)
            continue
        if not parent_id:
            parent_id = hashlib.blake2b(parent_text.encode("utf-8"), digest_size=8).hexdigest()
        grouped.setdefault(parent_id, []).append(candidate)

    for parent_id, children in grouped.items():
        first = children[0]
        parent_chunk = parent_by_id.get(parent_id)
        parent_text = (
            parent_chunk.text
            if parent_chunk is not None
            else str(first.get("metadata", {}).get("mom_with_weight", "") or first.get("text", ""))
        )
        score = sum(float(item.get("score", 0.0) or 0.0) for item in children) / len(children)
        rerank_score = sum(
            float(item.get("rerank_score", item.get("score", 0.0)) or 0.0) for item in children
        ) / len(children)
        term_similarity = (
            sum(float(item.get("term_similarity", 0.0) or 0.0) for item in children) / len(children)
        )
        vector_similarity = (
            sum(float(item.get("vector_similarity", 0.0) or 0.0) for item in children) / len(children)
        )
        expanded.append(
            {
                **first,
                "chunk_id": parent_id,
                "text": parent_text,
                "snippet": parent_text[:220],
                "block_ids": list(parent_chunk.block_ids) if parent_chunk is not None else first.get("block_ids", []),
                "section_path": list(parent_chunk.section_path) if parent_chunk is not None else first.get("section_path", []),
                "citation_anchor": (
                    parent_chunk.citation_anchor if parent_chunk is not None else first.get("citation_anchor", "")
                ),
                "page_no": parent_chunk.page_no if parent_chunk is not None else first.get("page_no"),
                "available_int": 0,
                "mom_id": "",
                "score": score,
                "similarity": score,
                "rerank_score": rerank_score,
                "term_similarity": term_similarity,
                "vector_similarity": vector_similarity,
                "source_child_ids": [item["chunk_id"] for item in children],
                "expanded_from_children": True,
            }
        )
    expanded.sort(
        key=lambda item: (
            float(item.get("rerank_score", item.get("score", 0.0)) or 0.0),
            float(item.get("score", 0.0) or 0.0),
        ),
        reverse=True,
    )
    return expanded


def _preview_hit(*, chunk: Chunk, score: float, explanation: str) -> dict[str, Any]:
    payload = asdict(chunk)
    payload.pop("topic_id", None)
    payload["score"] = round(score, 4)
    payload["similarity"] = round(score, 4)
    payload["snippet"] = chunk.text[:220]
    payload["explanation"] = explanation
    payload["modality"] = str(
        payload.get("metadata", {}).get("modality")
        or payload.get("metadata", {}).get("doc_type")
        or "text"
    )
    return payload


def _milvus_hit(*, hit: dict[str, Any], explanation: str) -> dict[str, Any]:
    payload = dict(hit)
    payload.pop("topic_id", None)
    payload["score"] = float(payload.get("score", 0.0) or 0.0)
    payload["similarity"] = float(payload.get("similarity", payload.get("score", 0.0)) or 0.0)
    payload["snippet"] = str(payload.get("snippet") or payload.get("text") or "")[:220]
    payload["explanation"] = explanation
    payload.setdefault("section_path", [])
    payload.setdefault("block_ids", [])
    payload.setdefault("tags", [])
    payload.setdefault("metadata", {})
    payload.setdefault(
        "modality",
        str(
            payload.get("metadata", {}).get("modality")
            or payload.get("metadata", {}).get("doc_type")
            or "text"
        ),
    )
    return payload


def _public_payloads(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_public_payload(row) for row in rows]


def _public_payload(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(row)
    payload.pop("topic_id", None)
    return payload


def _lexical_score(*, query: str, chunk: Chunk) -> float:
    searchable_text = " ".join(
        part for part in [chunk.title, " > ".join(chunk.section_path), chunk.text] if part
    ).lower()
    query_text = query.strip().lower()
    if not query_text or not searchable_text:
        return 0.0

    query_tokens = _tokenize(query_text)
    chunk_tokens = _tokenize(searchable_text)
    if not query_tokens or not chunk_tokens:
        return 0.0

    chunk_counter = Counter(chunk_tokens)
    overlap = sum(chunk_counter[token] for token in query_tokens)
    substring_bonus = 2.0 if query_text in searchable_text else 0.0
    return substring_bonus + overlap / math.sqrt(max(len(chunk_tokens), 1))


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]", text.lower())
