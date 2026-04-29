from fastapi.testclient import TestClient

from apps.api.main import create_app
from zhishu.api.dependencies import get_embedding_provider, get_file_store, get_vector_store
from zhishu.domain.sources import Source, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


def test_topics_api_creates_and_lists_topics(tmp_path) -> None:
    store = FileStore(tmp_path)
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    response = client.post(
        "/api/topics",
        json={"name": "RAG 学习", "description": "资料型 Agent", "tags": ["rag"]},
    )

    assert response.status_code == 201
    created = response.json()
    assert created["topic_id"].startswith("topic_")
    assert created["name"] == "RAG 学习"
    assert created["tags"] == ["rag"]

    list_response = client.get("/api/topics")

    assert list_response.status_code == 200
    assert list_response.json() == [created]


def test_sources_api_lists_sources_for_topic(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="Agent 论文", description="", tags=[])
    store.save_source(
        Source(
            source_id="src_001",
            topic_id=topic.topic_id,
            source_type=SourceType.PDF,
            title="Agent Paper",
            uri="file:///papers/agent.pdf",
        )
    )
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    response = client.get(f"/api/topics/{topic.topic_id}/sources")

    assert response.status_code == 200
    assert response.json()[0]["source_id"] == "src_001"
    assert response.json()[0]["source_type"] == "pdf"


def test_sources_api_imports_markdown_and_exposes_blocks(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG 学习", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    import_response = client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "markdown",
            "title": "Hybrid RAG Notes",
            "content": "# Hybrid RAG\n\n向量检索适合语义召回。",
            "tags": ["rag"],
        },
    )

    assert import_response.status_code == 201
    source = import_response.json()
    assert source["source_id"].startswith("src_")
    assert source["status"] == "completed"

    detail_response = client.get(f"/api/sources/{source['source_id']}")
    blocks_response = client.get(f"/api/sources/{source['source_id']}/blocks")
    chunks_response = client.get(f"/api/sources/{source['source_id']}/chunks")

    assert detail_response.status_code == 200
    assert blocks_response.status_code == 200
    assert chunks_response.status_code == 200
    assert blocks_response.json()[0]["block_type"] == "heading"
    assert blocks_response.json()[1]["section_path"] == ["Hybrid RAG"]
    assert chunks_response.json()[0]["section_path"] == ["Hybrid RAG"]
    assert chunks_response.json()[0]["citation_anchor"] == "b0002"


def test_sources_api_deletes_source(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="Agent 论文", description="", tags=[])
    source = Source(
        source_id="src_001",
        topic_id=topic.topic_id,
        source_type=SourceType.MARKDOWN,
        title="Agent Notes",
        uri="memory://agent.md",
    )
    store.save_source(source)
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    delete_response = client.delete("/api/sources/src_001")
    detail_response = client.get("/api/sources/src_001")

    assert delete_response.status_code == 204
    assert detail_response.status_code == 404


def test_sources_api_imports_web_html_content(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="网页资料", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    response = client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "web",
            "title": "Hybrid RAG Guide",
            "uri": "https://example.com/rag",
            "content": "<article><h1>Hybrid RAG</h1><p>网页正文可以被解析。</p></article>",
        },
    )

    assert response.status_code == 201
    source = response.json()
    assert source["source_type"] == "web"
    assert source["status"] == "completed"
    blocks_response = client.get(f"/api/sources/{source['source_id']}/blocks")
    assert blocks_response.json()[0]["block_type"] == "heading"


class _FakeEmbeddingProvider:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.entities: list[dict] = []

    def upsert_chunks(self, *, topic_id: str, entities: list[dict]) -> dict:
        self.entities.extend(entities)
        return {"collection_name": f"zhishu_{topic_id}", "entity_count": len(entities)}


def test_sources_api_indexes_source_chunks(tmp_path) -> None:
    store = FileStore(tmp_path)
    vector_store = _FakeVectorStore()
    topic = store.create_topic(name="检索链路", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: _FakeEmbeddingProvider()
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    client = TestClient(app)

    import_response = client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "markdown",
            "title": "Hybrid RAG Notes",
            "content": "# Hybrid RAG\n\n向量检索适合语义召回。",
            "tags": ["rag"],
        },
    )
    source_id = import_response.json()["source_id"]

    response = client.post(f"/api/sources/{source_id}/index")

    assert response.status_code == 200
    assert response.json()["source_id"] == source_id
    assert response.json()["indexed_chunk_count"] == 1
    assert response.json()["collection_name"] == f"zhishu_{topic.topic_id}"
    assert vector_store.entities[0]["tags"] == ["rag"]
    assert client.get(f"/api/sources/{source_id}").json()["status"] == "indexed"
