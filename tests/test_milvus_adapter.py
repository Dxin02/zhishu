import pytest

from zhishu.domain.chunks import Chunk
from zhishu.infrastructure.vectorstore.milvus import (
    MilvusAdapter,
    MilvusConfigurationError,
    MilvusSettings,
    build_milvus_adapter_from_env,
    build_search_filter,
    chunk_to_milvus_entity,
    collection_name_for_topic,
)


def test_collection_name_for_topic_is_stable_and_safe() -> None:
    assert collection_name_for_topic("Topic AI / Agent") == "zhishu_topic_ai_agent"
    assert collection_name_for_topic("  中文 Topic 01  ") == "zhishu_topic_01"


def test_chunk_to_milvus_entity_maps_chunk_fields() -> None:
    chunk = Chunk(
        chunk_id="chunk_001",
        source_id="src_001",
        topic_id="topic_ai",
        text="RAG 需要同时处理语义召回和关键词召回。",
        title="Hybrid RAG Notes",
        section_path=["RAG", "Hybrid"],
        block_ids=["b0001"],
        page_no=3,
        tags=["rag", "agent"],
        citation_anchor="p3#b0001",
        metadata={"source_type": "markdown", "language": "zh"},
    )

    entity = chunk_to_milvus_entity(chunk=chunk, dense_vector=[0.1, 0.2, 0.3])

    assert entity["id"] == "chunk_001"
    assert entity["chunk_id"] == "chunk_001"
    assert entity["source_id"] == "src_001"
    assert entity["topic_id"] == "topic_ai"
    assert entity["text"] == "RAG 需要同时处理语义召回和关键词召回。"
    assert entity["section_path"] == ["RAG", "Hybrid"]
    assert entity["section_path_text"] == "RAG > Hybrid"
    assert entity["block_ids"] == ["b0001"]
    assert entity["page_no"] == 3
    assert entity["tags"] == ["rag", "agent"]
    assert entity["source_type"] == "markdown"
    assert entity["metadata"]["language"] == "zh"
    assert entity["dense_vector"] == [0.1, 0.2, 0.3]


def test_build_search_filter_translates_topic_tags_and_sources() -> None:
    expr = build_search_filter(
        topic_id="topic_ai",
        tags=["rag", "agent"],
        source_ids=["src_001", "src_002"],
    )

    assert expr is not None
    assert 'topic_id == "topic_ai"' in expr
    assert 'ARRAY_CONTAINS_ANY(tags, ["rag", "agent"])' in expr
    assert 'source_id in ["src_001", "src_002"]' in expr
    assert expr.count("AND") == 2


def test_build_milvus_adapter_from_env_requires_uri() -> None:
    with pytest.raises(MilvusConfigurationError, match="ZHISHU_MILVUS_URI"):
        build_milvus_adapter_from_env(env={})


def test_build_milvus_adapter_from_env_uses_default_uri() -> None:
    adapter = build_milvus_adapter_from_env(env={}, default_uri="http://localhost:19530")

    assert adapter.settings.uri == "http://localhost:19530"
    assert adapter.settings.collection_prefix == "zhishu"


class _FakeMilvusClient:
    def __init__(self, *, has_collection: bool = False) -> None:
        self._has_collection = has_collection
        self.created: list[dict] = []
        self.upserts: list[dict] = []
        self.deletes: list[dict] = []

    def has_collection(self, *, collection_name: str) -> bool:
        return self._has_collection

    def create_collection(self, **kwargs) -> None:
        self.created.append(kwargs)
        self._has_collection = True

    def upsert(self, **kwargs) -> dict:
        self.upserts.append(kwargs)
        return {"upsert_count": len(kwargs["data"])}

    def delete(self, **kwargs) -> dict:
        self.deletes.append(kwargs)
        return {"delete_count": 2}


class _FakeMilvusAPI:
    class DataType:
        VARCHAR = "VARCHAR"
        ARRAY = "ARRAY"
        INT64 = "INT64"
        FLOAT_VECTOR = "FLOAT_VECTOR"
        JSON = "JSON"
        SPARSE_FLOAT_VECTOR = "SPARSE_FLOAT_VECTOR"

    class FunctionType:
        BM25 = "BM25"

    class Function:
        def __init__(self, **kwargs) -> None:
            self.name = kwargs["name"]
            self.kwargs = kwargs

    class Schema:
        def __init__(self) -> None:
            self.fields: list[dict] = []
            self.functions: list[object] = []

        def add_field(self, name, data_type, **kwargs) -> None:
            self.fields.append({"name": name, "data_type": data_type, **kwargs})

        def add_function(self, function) -> None:
            self.functions.append(function)

    class IndexParams(list):
        def add_index(self, **kwargs) -> None:
            self.append(kwargs)

    class MilvusClient:
        @staticmethod
        def create_schema(**_kwargs):
            return _FakeMilvusAPI.Schema()

        @staticmethod
        def prepare_index_params():
            return _FakeMilvusAPI.IndexParams()


def test_milvus_adapter_creates_schema_and_indexes(monkeypatch) -> None:
    monkeypatch.setattr("zhishu.infrastructure.vectorstore.milvus._load_milvus_api", _FakeMilvusAPI)
    client = _FakeMilvusClient()
    adapter = MilvusAdapter(settings=MilvusSettings(uri="http://localhost:19530"), client=client)

    info = adapter.ensure_collection(topic_id="topic_ai", dimension=3)

    assert info == {"collection_name": "zhishu_topic_ai", "created": True}
    schema = client.created[0]["schema"]
    index_params = client.created[0]["index_params"]
    field_names = [field["name"] for field in schema.fields]
    function_names = [function.name for function in schema.functions]
    index_fields = [item["field_name"] for item in index_params]
    assert "dense_vector" in field_names
    assert "sparse_vector" in field_names
    assert "metadata" in field_names
    assert "bm25_text_to_sparse" in function_names
    assert "dense_vector" in index_fields
    assert "sparse_vector" in index_fields


def test_milvus_adapter_upserts_chunks_and_deletes_source(monkeypatch) -> None:
    monkeypatch.setattr("zhishu.infrastructure.vectorstore.milvus._load_milvus_api", _FakeMilvusAPI)
    client = _FakeMilvusClient()
    adapter = MilvusAdapter(settings=MilvusSettings(uri="http://localhost:19530"), client=client)

    result = adapter.upsert_chunks(
        topic_id="topic_ai",
        entities=[
            {
                "id": "chunk_001",
                "chunk_id": "chunk_001",
                "source_id": "src_001",
                "topic_id": "topic_ai",
                "title": "Title",
                "text": "text",
                "section_path": [],
                "section_path_text": "",
                "block_ids": [],
                "page_no": None,
                "citation_anchor": "",
                "tags": [],
                "source_type": "markdown",
                "metadata": {},
                "dense_vector": [0.1, 0.2],
            }
        ],
    )
    delete_result = adapter.delete_source(topic_id="topic_ai", source_id="src_001")

    assert result == {"collection_name": "zhishu_topic_ai", "entity_count": 1}
    assert client.upserts[0]["collection_name"] == "zhishu_topic_ai"
    assert delete_result["deleted_count"] == 2
    assert 'source_id == "src_001"' in client.deletes[0]["filter"]

