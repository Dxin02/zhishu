from __future__ import annotations

import re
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
    query_analysis = dict(preview.get("query_analysis") or {})
    for key in ("reranked_hits", "sparse_hits", "dense_hits"):
        rows = preview.get(key) or []
        if rows:
            break
    else:
        rows = []

    rows = sorted(
        rows,
        key=lambda row: _citation_rank(row, query_analysis=query_analysis),
        reverse=True,
    )
    selected: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()
    seen_source_section_roles: set[tuple[str, str]] = set()
    for row in rows:
        if _should_skip_citation_row(row):
            continue
        judge_role = str(row.get("judge_role") or "").strip().lower()
        if judge_role == "noise":
            continue
        chunk_id = str(row.get("chunk_id") or "").strip()
        if not chunk_id or chunk_id in seen_chunk_ids:
            continue
        source_id = str(row.get("source_id") or "").strip()
        section_role = _citation_section_role(row)
        source_section_key = (source_id, section_role)
        if judge_role and source_id and section_role and section_role != "body" and source_section_key in seen_source_section_roles:
            continue
        if judge_role and _is_low_information_gain_row(row=row, selected=selected):
            continue
        seen_chunk_ids.add(chunk_id)
        selected.append(
            {
                "source_id": row.get("source_id", ""),
                "chunk_id": chunk_id,
                "title": row.get("title", ""),
                "section_path": row.get("section_path") or [],
                "citation_anchor": row.get("citation_anchor"),
                "snippet": _citation_snippet(row),
                "text": str(row.get("text") or row.get("snippet") or ""),
                "page_no": row.get("page_no"),
                "score": row.get("score", 0.0),
                "metadata": dict(row.get("metadata") or {}),
            }
        )
        if judge_role and source_id and section_role and section_role != "body":
            seen_source_section_roles.add(source_section_key)
        if len(selected) >= max(min(top_k, 8), 1):
            break
    return selected


def _citation_snippet(row: dict[str, Any]) -> str:
    text = str(row.get("text") or row.get("snippet") or "").strip()
    return text[:1400]


def _citation_rank(row: dict[str, Any], *, query_analysis: dict[str, Any]) -> float:
    judge_role = str(row.get("judge_role") or "").strip().lower()
    judge_score = float(row.get("judge_score", 0.0) or 0.0)
    if judge_role:
        role_priority = _citation_judge_role_priority(judge_role)
        base = float(row.get("rerank_score", row.get("score", 0.0)) or 0.0)
        return role_priority * 10.0 + judge_score * 2.0 + base * 0.05

    text = " ".join(
        str(part)
        for part in (
            row.get("title") or "",
            " ".join(str(item) for item in (row.get("section_path") or [])),
            row.get("text") or row.get("snippet") or "",
        )
    ).lower()
    query = str(query_analysis.get("rewritten_query") or "").lower()
    keywords = [
        str(keyword).lower()
        for keyword in (query_analysis.get("keywords") or [])
        if str(keyword).strip()
    ]
    base = float(row.get("rerank_score", row.get("score", 0.0)) or 0.0)
    raw_score = float(row.get("score", 0.0) or 0.0)
    keyword_bonus = min(
        sum(0.08 for keyword in keywords if keyword and keyword in text),
        0.4,
    )
    numeric_bonus = 0.0
    if _asks_for_number_or_comparison(query) and any(char.isdigit() for char in text):
        numeric_bonus += 0.18
    if "eagle" in query and "eagle" in text:
        numeric_bonus += 0.12
    if any(term in query for term in ("speedup", "加速")) and any(
        term in text for term in ("speedup", "加速", "×", "x")
    ):
        numeric_bonus += 0.12
    section_bonus = 0.06 if any(section in text for section in ("result", "experiment", "模型", "instruct")) else 0.0
    media_bonus = _citation_media_bonus(query=query, row=row, text=text)
    section_prior = _citation_section_prior(query=query, row=row, text=text)
    same_source_bonus = _citation_source_bonus(row=row, query_analysis=query_analysis)
    parent_bonus = _expanded_parent_bonus(row=row)
    return base + raw_score * 0.05 + keyword_bonus + numeric_bonus + section_bonus + media_bonus + section_prior + same_source_bonus + parent_bonus


def _citation_source_bonus(*, row: dict[str, Any], query_analysis: dict[str, Any]) -> float:
    rewritten_query = str(query_analysis.get("rewritten_query") or "").lower()
    title = str(row.get("title") or "").lower()
    if not rewritten_query or not title:
        return 0.0
    for token in rewritten_query.split():
        normalized = token.strip("?:,.-_()[]{}")
        if len(normalized) < 4:
            continue
        if normalized in title:
            return 0.18
    return 0.0


def _expanded_parent_bonus(*, row: dict[str, Any]) -> float:
    if row.get("expanded_from_children"):
        return 0.14
    child_ids = row.get("source_child_ids") or []
    if isinstance(child_ids, list) and len(child_ids) >= 2:
        return 0.1
    return 0.0


def _citation_judge_role_priority(role: str) -> int:
    if role == "primary":
        return 4
    if role == "contrast":
        return 3
    if role == "supplemental":
        return 2
    if role == "noise":
        return 0
    return 1


def _citation_section_role(row: dict[str, Any]) -> str:
    joined = " ".join(str(item) for item in (row.get("section_path") or [])).lower()
    if "abstract" in joined:
        return "abstract"
    if "introduction" in joined:
        return "introduction"
    if any(token in joined for token in ("background", "motivation", "overview", "problem")):
        return "background"
    if "conclusion" in joined:
        return "conclusion"
    if any(token in joined for token in ("result", "results", "experiment", "ablation", "benchmark", "performance")):
        return "results"
    if any(token in joined for token in ("appendix", "references", "acknowledgements", "limitations", "environment details")):
        return "details"
    return "body"


def _is_low_information_gain_row(
    *,
    row: dict[str, Any],
    selected: list[dict[str, Any]],
) -> bool:
    source_id = str(row.get("source_id") or "").strip()
    if not source_id:
        return False
    current_tokens = _citation_text_tokens(str(row.get("text") or row.get("snippet") or ""))
    if len(current_tokens) < 5:
        return False
    for item in selected:
        if str(item.get("source_id") or "").strip() != source_id:
            continue
        existing_tokens = _citation_text_tokens(str(item.get("text") or item.get("snippet") or ""))
        if len(existing_tokens) < 5:
            continue
        overlap = len(current_tokens & existing_tokens) / max(len(current_tokens | existing_tokens), 1)
        if overlap >= 0.72:
            return True
    return False


def _citation_text_tokens(text: str) -> set[str]:
    lowered = (text or "").lower()
    return {token for token in re.findall(r"[a-z0-9_]+", lowered) if token}


def _asks_for_number_or_comparison(query: str) -> bool:
    markers = (
        "how much",
        "how many",
        "speedup",
        "compare",
        "compared",
        "improvement",
        "多少",
        "几",
        "对比",
        "相比",
        "加速",
    )
    return any(marker in query for marker in markers)


def _citation_media_bonus(*, query: str, row: dict[str, Any], text: str) -> float:
    metadata = dict(row.get("metadata") or {})
    modality = str(
        metadata.get("modality")
        or metadata.get("doc_type")
        or metadata.get("media_block_type")
        or ""
    ).lower()
    has_assets = bool(metadata.get("asset_refs"))
    if not _asks_for_figure_or_media(query):
        return 0.0

    bonus = 0.0
    if modality in {"image", "figure", "chart", "table"} or has_assets:
        bonus += 0.24
    elif any(marker in text for marker in ("figure ", "figure.", "figure:", "table ", "chart ")):
        bonus -= 0.1
    return bonus


def _citation_section_prior(*, query: str, row: dict[str, Any], text: str) -> float:
    joined_path = " ".join(str(item) for item in (row.get("section_path") or [])).lower()
    bonus = 0.0
    if _is_problem_query(query):
        if any(token in joined_path for token in ("abstract", "introduction", "background", "motivation", "overview")):
            bonus += 0.16
        if any(token in joined_path for token in ("experiment", "ablation", "benchmark", "result")):
            bonus -= 0.12
    elif _asks_for_figure_or_media(query):
        if "figure" in joined_path or "overview" in joined_path:
            bonus += 0.08
    if any(token in joined_path for token in ("references", "acknowledgements", "appendix")):
        bonus -= 0.2
    if "display" in joined_path or "部分内容展示" in joined_path:
        bonus -= 0.08
    if _is_problem_query(query) and any(term in text for term in ("experiment", "benchmark", "ablation")):
        bonus -= 0.04
    return bonus


def _asks_for_figure_or_media(query: str) -> bool:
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


def _should_skip_citation_row(row: dict[str, Any]) -> bool:
    section_path = " ".join(str(item) for item in (row.get("section_path") or []))
    snippet = str(row.get("snippet") or row.get("text") or "")
    lowered_path = section_path.lower()
    lowered_snippet = snippet.lower()

    setup_path_markers = (
        "模型下载",
        "下载",
        "安装",
        "embedding 模型权重",
        "Acknowledgements",
        "References",
    )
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
    query_enhancer=None,
    reranker=None,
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
            query_enhancer=query_enhancer,
            reranker=reranker,
        )
        citations = select_citations(preview, top_k=top_k)
        return {
            "rewritten_query": preview.get("rewritten_query", query),
            "citations": citations,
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
