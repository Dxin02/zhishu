from __future__ import annotations

from typing import Any, Awaitable, Callable

from zhishu.application.retrieval.preview import preview_space_retrieval
from zhishu.infrastructure.vectorstore.milvus import MilvusConfigurationError

ToolExecutor = Callable[..., Awaitable[dict[str, Any]]]


def preview_to_retrieval(
    preview: dict[str, Any],
    citations: list[dict[str, Any]],
) -> dict[str, Any]:
    index = preview.get("index") or {}
    return {
        "mode": index.get("mode", "unknown"),
        "indexed_source_count": int(index.get("indexed_source_count", 0)),
        "indexed_chunk_count": int(index.get("indexed_chunk_count", 0)),
        "dense_hit_count": len(preview.get("dense_hits") or []),
        "sparse_hit_count": len(preview.get("sparse_hits") or []),
        "reranked_hit_count": len(preview.get("reranked_hits") or []),
        "used_hit_count": len(citations),
    }


def select_citations(preview: dict[str, Any], *, top_k: int) -> list[dict[str, Any]]:
    for key in ("reranked_hits", "sparse_hits", "dense_hits"):
        rows = preview.get(key) or []
        if rows:
            break
    else:
        rows = []

    selected: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()
    for row in rows:
        if _should_skip_citation_row(row):
            continue
        chunk_id = str(row.get("chunk_id") or "").strip()
        if not chunk_id or chunk_id in seen_chunk_ids:
            continue
        seen_chunk_ids.add(chunk_id)
        selected.append(
            {
                "source_id": row.get("source_id", ""),
                "chunk_id": chunk_id,
                "title": row.get("title", ""),
                "section_path": row.get("section_path") or [],
                "citation_anchor": row.get("citation_anchor"),
                "snippet": row.get("snippet", ""),
                "score": row.get("score", 0.0),
            }
        )
        if len(selected) >= max(min(top_k, 4), 1):
            break
    return selected


def select_related_hits(
    preview: dict[str, Any],
    *,
    citations: list[dict[str, Any]],
    limit: int = 2,
) -> list[dict[str, Any]]:
    selected_ids = {str(item.get("chunk_id") or "") for item in citations}
    primary_section = list((citations[0].get("section_path") or [])) if citations else []
    related: list[dict[str, Any]] = []
    for key in ("reranked_hits", "sparse_hits", "dense_hits"):
        for row in preview.get(key) or []:
            chunk_id = str(row.get("chunk_id") or "").strip()
            if not chunk_id or chunk_id in selected_ids:
                continue
            row_section = list(row.get("section_path") or [])
            if primary_section and row_section != primary_section:
                continue
            related.append(
                {
                    "chunk_id": chunk_id,
                    "title": row.get("title", ""),
                    "section_path": row_section,
                    "snippet": row.get("snippet", ""),
                    "score": row.get("score", 0.0),
                }
            )
            if len(related) >= limit:
                return related
    return related


def _should_skip_citation_row(row: dict[str, Any]) -> bool:
    section_path = " ".join(str(item) for item in (row.get("section_path") or []))
    snippet = str(row.get("snippet") or row.get("text") or "")
    lowered_path = section_path.lower()
    lowered_snippet = snippet.lower()

    setup_path_markers = ("模型下载", "下载", "安装", "embedding 模型权重")
    setup_snippet_markers = (
        "pip install",
        "snapshot_download",
        "from modelscope import",
        "cache_dir",
        "model_id",
    )
    if any(marker in section_path for marker in setup_path_markers):
        return True
    if any(marker in lowered_snippet for marker in setup_snippet_markers):
        return True
    if "embedding" in lowered_path and "下载" in section_path:
        return True
    return False


def build_retrieve_knowledge_executor(
    *,
    store,
    embedding_provider=None,
    vector_store=None,
) -> ToolExecutor:
    async def execute(**kwargs: Any) -> dict[str, Any]:
        query = str(kwargs["query"])
        top_k = int(kwargs.get("top_k", 5) or 5)
        retrieval_mode = str(kwargs.get("retrieval_mode") or "milvus")
        if retrieval_mode == "milvus" and (
            embedding_provider is None or vector_store is None
        ):
            raise MilvusConfigurationError(
                "Milvus retrieval requires embedding_provider and vector_store"
            )
        preview = preview_space_retrieval(
            store=store,
            space_id=str(kwargs["space_id"]),
            kb_ids=list(kwargs.get("kb_ids") or []),
            query=query,
            top_k=top_k,
            tags=list(kwargs.get("tags") or []),
            source_ids=list(kwargs.get("source_ids") or []),
            retrieval_mode=retrieval_mode,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
        )
        citations = select_citations(preview, top_k=top_k)
        related_hits = select_related_hits(preview, citations=citations, limit=2)
        return {
            "rewritten_query": preview.get("rewritten_query", query),
            "citations": citations,
            "related_hits": related_hits,
            "retrieval": preview_to_retrieval(preview, citations),
            "preview": preview,
        }

    return execute


class RetrieveKnowledgeTool:
    name = "retrieve_knowledge"

    def __init__(self, executor: ToolExecutor | None = None) -> None:
        self._executor = executor

    @property
    def definition(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": "Retrieve grounded evidence from the current space knowledge base.",
            "parameters": {
                "type": "object",
                "properties": {
                    "space_id": {"type": "string"},
                    "session_id": {"type": "string"},
                    "query": {"type": "string"},
                    "kb_ids": {"type": "array", "items": {"type": "string"}},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "source_ids": {"type": "array", "items": {"type": "string"}},
                    "retrieval_mode": {"type": "string"},
                    "top_k": {"type": "integer"},
                },
                "required": ["space_id", "session_id", "query"],
            },
        }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        if self._executor is None:
            raise RuntimeError("retrieve_knowledge tool is not executable in this registry")
        return await self._executor(**kwargs)
