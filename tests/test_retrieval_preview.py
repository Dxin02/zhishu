from fastapi.testclient import TestClient

from apps.api.main import create_app
from zhishu.api.dependencies import get_embedding_provider, get_file_store, get_vector_store
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


class _FakeEmbeddingProvider:
    def __init__(self) -> None:
        self.query_calls: list[str] = []

    def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        return [0.1, 0.2, 0.3]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.dense_calls: list[dict] = []
        self.sparse_calls: list[dict] = []
        self.hybrid_calls: list[dict] = []

    def search_dense(self, **kwargs) -> list[dict]:
        self.dense_calls.append(kwargs)
        return [
            {
                "chunk_id": "chunk_dense",
                "source_id": "src_001",
                "topic_id": kwargs["topic_id"],
                "title": "Dense Hit",
                "text": "稠密向量命中语义相近内容。",
                "section_path": ["RAG"],
                "block_ids": ["b0001"],
                "page_no": -1,
                "citation_anchor": "b0001",
                "tags": ["rag"],
                "metadata": {"source_type": "markdown"},
                "score": 0.91,
            }
        ]

    def search_sparse(self, **kwargs) -> list[dict]:
        self.sparse_calls.append(kwargs)
        return [
            {
                "chunk_id": "chunk_sparse",
                "source_id": "src_001",
                "topic_id": kwargs["topic_id"],
                "title": "Sparse Hit",
                "text": "稀疏检索命中关键词。",
                "section_path": ["RAG"],
                "block_ids": ["b0002"],
                "page_no": -1,
                "citation_anchor": "b0002",
                "tags": ["rag"],
                "metadata": {"source_type": "markdown"},
                "score": 3.5,
            }
        ]

    def hybrid_search(self, **kwargs) -> list[dict]:
        self.hybrid_calls.append(kwargs)
        return [
            {
                "chunk_id": "chunk_hybrid",
                "source_id": "src_001",
                "topic_id": kwargs["topic_id"],
                "title": "Hybrid Hit",
                "text": "混合检索融合语义和关键词证据。",
                "section_path": ["RAG"],
                "block_ids": ["b0003"],
                "page_no": -1,
                "citation_anchor": "b0003",
                "tags": ["rag"],
                "metadata": {"source_type": "markdown"},
                "score": 0.99,
            }
        ]


def test_retrieve_preview_returns_lexical_hits_for_topic(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG 学习", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    source_response = client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "markdown",
            "title": "Hybrid RAG Notes",
            "content": "# Hybrid RAG\n\n向量检索适合语义召回。\n\n## Rerank\n\n重排提升证据质量。",
            "tags": ["rag"],
        },
    )
    source_id = source_response.json()["source_id"]

    response = client.post(
        f"/api/topics/{topic.topic_id}/retrieve-preview",
        json={"query": "向量检索", "top_k": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["query"] == "向量检索"
    assert payload["filters"]["topic_id"] == topic.topic_id
    assert payload["dense_hits"] == []
    assert payload["sparse_hits"][0]["source_id"] == source_id
    assert payload["sparse_hits"][0]["citation_anchor"] == "b0002"
    assert payload["reranked_hits"] == payload["sparse_hits"]
    assert payload["index"]["mode"] == "local_lexical_preview"


def test_retrieve_preview_applies_tag_filter(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="学习资料", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "markdown",
            "title": "RAG Notes",
            "content": "# RAG\n\n向量检索适合语义召回。",
            "tags": ["rag"],
        },
    )
    client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "markdown",
            "title": "Math Notes",
            "content": "# Math\n\n向量也可以表示数学对象。",
            "tags": ["math"],
        },
    )

    response = client.post(
        f"/api/topics/{topic.topic_id}/retrieve-preview",
        json={"query": "向量", "tags": ["math"]},
    )

    assert response.status_code == 200
    assert response.json()["sparse_hits"][0]["title"] == "Math Notes"
    assert response.json()["filters"]["tags"] == ["math"]


def test_retrieve_preview_milvus_mode_uses_embedding_and_vector_store(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG 学习", description="", tags=[])
    embedding_provider = _FakeEmbeddingProvider()
    vector_store = _FakeVectorStore()
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: embedding_provider
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    client = TestClient(app)

    response = client.post(
        f"/api/topics/{topic.topic_id}/retrieve-preview",
        json={
            "query": "混合检索",
            "top_k": 2,
            "retrieval_mode": "milvus",
            "tags": ["rag"],
            "source_ids": ["src_001"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert embedding_provider.query_calls == ["混合检索"]
    assert vector_store.dense_calls[0]["query_vector"] == [0.1, 0.2, 0.3]
    assert vector_store.sparse_calls[0]["query_text"] == "混合检索"
    assert vector_store.hybrid_calls[0]["top_k"] == 20
    assert 'topic_id == "' in vector_store.hybrid_calls[0]["filter_expr"]
    assert 'ARRAY_CONTAINS_ANY(tags, ["rag"])' in vector_store.hybrid_calls[0]["filter_expr"]
    assert 'source_id in ["src_001"]' in vector_store.hybrid_calls[0]["filter_expr"]
    assert payload["query_analysis"]["original_query"] == "混合检索"
    assert payload["query_analysis"]["rewritten_query"] == "混合检索"
    assert "混合" in payload["query_analysis"]["keywords"]
    assert payload["index"]["mode"] == "milvus"
    assert payload["dense_hits"][0]["explanation"]
    assert payload["index"]["debug"]["sparse_raw_hits"][0]["score"] == 3.5
    assert payload["index"]["debug"]["fused_candidates"]
    assert payload["index"]["debug"]["page_candidates"]
    assert payload["reranked_hits"][0]["snippet"]
    assert payload["reranked_hits"][0]["explanation"]


def test_retrieve_preview_milvus_expands_parent_after_page_cutoff(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG 学习", description="", tags=[])
    embedding_provider = _FakeEmbeddingProvider()
    vector_store = _FakeVectorStore()
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: embedding_provider
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    client = TestClient(app)

    source = Source(
        source_id="src_001",
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="RAGFlow.pdf",
        uri="file:///tmp/ragflow.pdf",
        status=SourceStatus.CHUNKED,
        tags=["rag"],
    )
    store.save_source(source)
    parent_text = "hybrid retrieve semantic recall with parent context"
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="child_best",
                source_id=source.source_id,
                topic_id=topic.topic_id,
                text="hybrid retrieve semantic recall",
                title=source.title,
                tags=["rag"],
                citation_anchor="b1",
                metadata={"mom_with_weight": parent_text, "mom_id": "parent_001"},
            ),
            Chunk(
                chunk_id="child_low_1",
                source_id=source.source_id,
                topic_id=topic.topic_id,
                text="hybrid",
                title=source.title,
                tags=["rag"],
                citation_anchor="b2",
                metadata={"mom_with_weight": parent_text, "mom_id": "parent_001"},
            ),
            Chunk(
                chunk_id="child_low_2",
                source_id=source.source_id,
                topic_id=topic.topic_id,
                text="retrieve",
                title=source.title,
                tags=["rag"],
                citation_anchor="b3",
                metadata={"mom_with_weight": parent_text, "mom_id": "parent_001"},
            ),
            Chunk(
                chunk_id="standalone_1",
                source_id=source.source_id,
                topic_id=topic.topic_id,
                text="retrieve ranking practice",
                title=source.title,
                tags=["rag"],
                citation_anchor="b4",
                metadata={},
            ),
        ],
    )

    vector_store.search_dense = lambda **kwargs: [
        {
            "chunk_id": "child_best",
            "source_id": source.source_id,
            "topic_id": topic.topic_id,
            "score": 0.95,
        },
        {
            "chunk_id": "standalone_1",
            "source_id": source.source_id,
            "topic_id": topic.topic_id,
            "score": 0.84,
        },
        {
            "chunk_id": "child_low_1",
            "source_id": source.source_id,
            "topic_id": topic.topic_id,
            "score": 0.40,
        },
        {
            "chunk_id": "child_low_2",
            "source_id": source.source_id,
            "topic_id": topic.topic_id,
            "score": 0.30,
        },
    ]
    vector_store.search_sparse = lambda **kwargs: []
    vector_store.hybrid_search = lambda **kwargs: []

    response = client.post(
        f"/api/topics/{topic.topic_id}/retrieve-preview",
        json={"query": "hybrid retrieve", "top_k": 1, "retrieval_mode": "milvus"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["reranked_hits"][0]["chunk_id"] == "parent_001"
    assert payload["reranked_hits"][0]["source_child_ids"] == ["child_best"]
    assert payload["index"]["debug"]["page_candidates"][0]["chunk_id"] == "child_best"


def test_retrieve_preview_auto_falls_back_to_lexical_when_milvus_unavailable(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG 学习", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: (_ for _ in ()).throw(
        RuntimeError("embedding not configured")
    )
    client = TestClient(app)

    client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "markdown",
            "title": "Fallback Notes",
            "content": "# RAG\n\n本地 lexical fallback 可以检索关键词。",
            "tags": ["rag"],
        },
    )
    response = client.post(
        f"/api/topics/{topic.topic_id}/retrieve-preview",
        json={"query": "fallback", "retrieval_mode": "auto"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["index"]["mode"] == "local_lexical_preview"
    assert payload["index"]["requested_mode"] == "auto"
    assert "fallback_reason" in payload["index"]
    assert payload["sparse_hits"][0]["title"] == "Fallback Notes"
