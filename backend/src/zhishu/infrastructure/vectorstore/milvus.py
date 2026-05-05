"""Milvus 向量库适配层。

Milvus 负责真正的向量索引、BM25 稀疏检索与 Hybrid Search。这里保持“薄封装”：
只处理 collection 命名、schema、entity 映射、filter 表达式和 SDK 调用，不把业务流程写进来。
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from zhishu.domain.chunks import Chunk


class MilvusConfigurationError(RuntimeError):
    """Milvus 配置不完整或 pymilvus 依赖缺失。"""


@dataclass(slots=True)
class MilvusSettings:
    uri: str
    token: str | None = None
    database: str | None = None
    collection_prefix: str = "zhishu"


class MilvusAdapter:
    """围绕 pymilvus 的最小适配器。

    真实 MilvusClient 延迟创建；测试可以直接注入 fake client。这样 API 层和业务层
    不需要关心 pymilvus 的 schema/index 细节，也不会因为本地没装 Milvus 依赖而无法启动。
    """

    def __init__(self, *, settings: MilvusSettings, client: Any | None = None) -> None:
        self.settings = settings
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            api = _load_milvus_api()
            kwargs: dict[str, Any] = {"uri": self.settings.uri}
            if self.settings.token:
                kwargs["token"] = self.settings.token
            if self.settings.database:
                kwargs["db_name"] = self.settings.database
            self._client = api.MilvusClient(**kwargs)
        return self._client

    def collection_name(self, kb_id: str) -> str:
        return collection_name_for_kb(kb_id, prefix=self.settings.collection_prefix)

    def ensure_collection(self, *, kb_id: str, dimension: int) -> dict[str, Any]:
        """确保 kb 对应 collection 存在。

        当前按 kb 拆 collection，优点是隔离直观、删除/调试方便；后续数据量上来后，
        可以平滑迁移到单 collection + kb_id filter。`topic_id` 字段仅作为历史兼容 alias。
        """

        collection_name = self.collection_name(kb_id)
        if self.client.has_collection(collection_name=collection_name):
            return {"collection_name": collection_name, "created": False}

        api = _load_milvus_api()
        schema = api.MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", api.DataType.VARCHAR, is_primary=True, max_length=128)
        schema.add_field("chunk_id", api.DataType.VARCHAR, max_length=128)
        schema.add_field("source_id", api.DataType.VARCHAR, max_length=128)
        schema.add_field("topic_id", api.DataType.VARCHAR, max_length=128)
        schema.add_field("kb_id", api.DataType.VARCHAR, max_length=128)
        schema.add_field("space_id", api.DataType.VARCHAR, max_length=128)
        schema.add_field("title", api.DataType.VARCHAR, max_length=512)
        schema.add_field("text", api.DataType.VARCHAR, max_length=65535)
        schema.add_field(
            "section_path",
            api.DataType.ARRAY,
            element_type=api.DataType.VARCHAR,
            max_capacity=32,
            max_length=256,
        )
        schema.add_field("section_path_text", api.DataType.VARCHAR, max_length=2048)
        schema.add_field(
            "block_ids",
            api.DataType.ARRAY,
            element_type=api.DataType.VARCHAR,
            max_capacity=64,
            max_length=128,
        )
        schema.add_field("page_no", api.DataType.INT64)
        schema.add_field("citation_anchor", api.DataType.VARCHAR, max_length=256)
        schema.add_field(
            "tags",
            api.DataType.ARRAY,
            element_type=api.DataType.VARCHAR,
            max_capacity=32,
            max_length=128,
        )
        schema.add_field("available_int", api.DataType.INT64)
        schema.add_field("mom_id", api.DataType.VARCHAR, max_length=128)
        schema.add_field("source_type", api.DataType.VARCHAR, max_length=64)
        schema.add_field("modality", api.DataType.VARCHAR, max_length=32)
        schema.add_field("metadata", api.DataType.JSON)
        schema.add_field("dense_vector", api.DataType.FLOAT_VECTOR, dim=dimension)
        schema.add_field("sparse_vector", api.DataType.SPARSE_FLOAT_VECTOR)
        schema.add_function(
            api.Function(
                name="bm25_text_to_sparse",
                function_type=api.FunctionType.BM25,
                input_field_names=["text"],
                output_field_names=["sparse_vector"],
            )
        )

        index_params = api.MilvusClient.prepare_index_params()
        index_params.add_index(
            field_name="dense_vector",
            index_name="dense_auto_index",
            index_type="AUTOINDEX",
            metric_type="COSINE",
        )
        index_params.add_index(
            field_name="sparse_vector",
            index_name="sparse_bm25_index",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="BM25",
        )
        self.client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params,
        )
        return {"collection_name": collection_name, "created": True}

    def upsert_chunks(self, *, kb_id: str, entities: list[dict[str, Any]]) -> dict[str, Any]:
        collection_name = self.collection_name(kb_id)
        if entities:
            self.ensure_collection(kb_id=kb_id, dimension=len(entities[0]["dense_vector"]))
            self.client.upsert(collection_name=collection_name, data=entities)
        return {"collection_name": collection_name, "entity_count": len(entities)}

    def delete_source(self, *, kb_id: str, source_id: str) -> dict[str, Any]:
        collection_name = self.collection_name(kb_id)
        if not self.client.has_collection(collection_name=collection_name):
            return {"collection_name": collection_name, "deleted_count": 0}
        result = self.client.delete(
            collection_name=collection_name,
            filter=f"source_id == {json.dumps(source_id, ensure_ascii=False)}",
        )
        return {
            "collection_name": collection_name,
            "deleted_count": _delete_count_from_result(result),
        }

    def search_dense(
        self,
        *,
        kb_id: str,
        query_vector: list[float],
        filter_expr: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        rows = self.client.search(
            collection_name=self.collection_name(kb_id),
            data=[query_vector],
            anns_field="dense_vector",
            filter=filter_expr or "",
            limit=top_k,
            output_fields=_default_output_fields(),
            search_params={"metric_type": "COSINE"},
        )
        return _first_query_rows(rows)

    def search_sparse(
        self,
        *,
        kb_id: str,
        query_text: str,
        filter_expr: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        rows = self.client.search(
            collection_name=self.collection_name(kb_id),
            data=[query_text],
            anns_field="sparse_vector",
            filter=filter_expr or "",
            limit=top_k,
            output_fields=_default_output_fields(),
            search_params={"metric_type": "BM25"},
        )
        return _first_query_rows(rows)

    def hybrid_search(
        self,
        *,
        kb_id: str,
        query_vector: list[float],
        query_text: str,
        filter_expr: str | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        api = _load_milvus_api()
        requests = [
            api.AnnSearchRequest(
                data=[query_vector],
                anns_field="dense_vector",
                param={"metric_type": "COSINE"},
                limit=top_k,
                expr=filter_expr or "",
            ),
            api.AnnSearchRequest(
                data=[query_text],
                anns_field="sparse_vector",
                param={"metric_type": "BM25"},
                limit=top_k,
                expr=filter_expr or "",
            ),
        ]
        rows = self.client.hybrid_search(
            collection_name=self.collection_name(kb_id),
            reqs=requests,
            ranker=api.RRFRanker(),
            limit=top_k,
            output_fields=_default_output_fields(),
        )
        return _first_query_rows(rows)


def build_milvus_adapter_from_env(
    *,
    env: Mapping[str, str] | None = None,
    client: Any | None = None,
    default_uri: str | None = None,
) -> MilvusAdapter:
    # 这里同样不能把空字典当成“未传入”，否则 default_uri / 缺省报错行为会失真。
    source = env if env is not None else os.environ
    uri = source.get("ZHISHU_MILVUS_URI", "").strip() or (default_uri or "").strip()
    if not uri:
        raise MilvusConfigurationError("Missing ZHISHU_MILVUS_URI for Milvus retrieval")
    settings = MilvusSettings(
        uri=uri,
        token=_optional_env(source, "ZHISHU_MILVUS_TOKEN"),
        database=_optional_env(source, "ZHISHU_MILVUS_DATABASE"),
        collection_prefix=_optional_env(source, "ZHISHU_MILVUS_COLLECTION_PREFIX") or "zhishu",
    )
    return MilvusAdapter(settings=settings, client=client)


def collection_name_for_kb(kb_id: str, *, prefix: str = "zhishu") -> str:
    normalized = re.sub(r"[^0-9A-Za-z]+", "_", kb_id).strip("_").lower()
    return f"{prefix}_{normalized or 'kb'}"


def collection_name_for_topic(topic_id: str, *, prefix: str = "zhishu") -> str:
    """Deprecated compatibility alias for older tests and scripts."""

    return collection_name_for_kb(topic_id, prefix=prefix)


def chunk_to_milvus_entity(*, chunk: Chunk, dense_vector: list[float]) -> dict[str, Any]:
    """把领域层 Chunk 转成 Milvus entity。

    注意这里保留 citation_anchor、section_path、block_ids，目的是让检索结果能回到原文证据，
    而不是只返回一段无法解释来源的文本。
    """

    return {
        "id": chunk.chunk_id,
        "chunk_id": chunk.chunk_id,
        "source_id": chunk.source_id,
        "topic_id": chunk.topic_id,
        "kb_id": chunk.kb_id,
        "space_id": chunk.space_id,
        "title": chunk.title,
        "text": chunk.text,
        "section_path": list(chunk.section_path),
        "section_path_text": " > ".join(chunk.section_path),
        "block_ids": list(chunk.block_ids),
        "page_no": chunk.page_no if chunk.page_no is not None else -1,
        "citation_anchor": chunk.citation_anchor,
        "tags": [str(tag) for tag in chunk.tags],
        "available_int": int(chunk.available_int),
        "mom_id": str(chunk.mom_id or ""),
        "source_type": str(chunk.metadata.get("source_type", "")),
        "modality": str(
            chunk.metadata.get("modality")
            or chunk.metadata.get("doc_type")
            or "text"
        ),
        "metadata": dict(chunk.metadata),
        "dense_vector": dense_vector,
    }


def build_search_filter(
    *,
    kb_id: str | None = None,
    space_id: str | None = None,
    tags: list[str] | None = None,
    source_ids: list[str] | None = None,
    include_topic_alias: bool = True,
) -> str | None:
    """构建 Milvus filter 表达式。

    filter 只承载确定性的元数据约束；语义相关性仍交给 dense/sparse/hybrid 检索计算。
    """

    clauses: list[str] = []
    if kb_id and kb_id.strip():
        normalized_kb_id = kb_id.strip()
        clauses.append(f"kb_id == {json.dumps(normalized_kb_id, ensure_ascii=False)}")
        if include_topic_alias:
            clauses.append(f"topic_id == {json.dumps(normalized_kb_id, ensure_ascii=False)}")
    if space_id and space_id.strip():
        clauses.append(f"space_id == {json.dumps(space_id.strip(), ensure_ascii=False)}")

    normalized_tags = [tag.strip() for tag in (tags or []) if isinstance(tag, str) and tag.strip()]
    if normalized_tags:
        clauses.append(
            f"ARRAY_CONTAINS_ANY(tags, {json.dumps(normalized_tags, ensure_ascii=False)})"
        )

    normalized_source_ids = [
        source_id.strip()
        for source_id in (source_ids or [])
        if isinstance(source_id, str) and source_id.strip()
    ]
    if normalized_source_ids:
        clauses.append(f"source_id in {json.dumps(normalized_source_ids, ensure_ascii=False)}")

    return " AND ".join(clauses) if clauses else None


def _optional_env(source: Mapping[str, str], key: str) -> str | None:
    value = source.get(key)
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _load_milvus_api():
    try:
        from pymilvus import (
            AnnSearchRequest,
            DataType,
            Function,
            FunctionType,
            MilvusClient,
            RRFRanker,
        )
    except ImportError as exc:  # pragma: no cover - 依赖缺失由运行环境触发
        raise MilvusConfigurationError(
            "pymilvus is required for Milvus-backed retrieval. Install `zhishu[retrieval]`."
        ) from exc

    return type(
        "MilvusAPI",
        (),
        {
            "AnnSearchRequest": AnnSearchRequest,
            "DataType": DataType,
            "Function": Function,
            "FunctionType": FunctionType,
            "MilvusClient": MilvusClient,
            "RRFRanker": RRFRanker,
        },
    )


def _default_output_fields() -> list[str]:
    return [
        "chunk_id",
        "source_id",
        "topic_id",
        "kb_id",
        "space_id",
        "title",
        "text",
        "section_path",
        "section_path_text",
        "block_ids",
        "page_no",
        "citation_anchor",
        "tags",
        "available_int",
        "mom_id",
        "source_type",
        "modality",
        "metadata",
    ]


def _delete_count_from_result(result: Any) -> int:
    if isinstance(result, dict):
        return int(result.get("delete_count", result.get("deleted_count", 0)) or 0)
    if isinstance(result, list):
        if result and all(isinstance(item, dict) for item in result):
            return int(sum(int(item.get("delete_count", item.get("deleted_count", 0)) or 0) for item in result))
        return len(result)
    for attr in ("delete_count", "deleted_count"):
        value = getattr(result, attr, None)
        if value is not None:
            return int(value)
    return 0


def _first_query_rows(rows: Any) -> list[dict[str, Any]]:
    if not rows:
        return []
    first = rows[0]
    return [_normalize_hit(row) for row in first]


def _normalize_hit(row: Any) -> dict[str, Any]:
    entity = {}
    if isinstance(row, dict):
        entity = dict(row.get("entity") or row)
        score = row.get("distance", row.get("score", 0.0))
    else:
        entity = dict(getattr(row, "entity", {}) or {})
        score = getattr(row, "distance", getattr(row, "score", 0.0))
    normalized = _to_jsonable(entity)
    normalized["score"] = float(score or 0.0)
    normalized["snippet"] = str(normalized.get("text", ""))[:220]
    return normalized


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _to_jsonable(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_to_jsonable(item) for item in value]
    return value
