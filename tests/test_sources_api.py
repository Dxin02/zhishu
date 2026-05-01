from fastapi.testclient import TestClient

from apps.api.main import create_app
from zhishu.api.dependencies import get_embedding_provider, get_file_store, get_vector_store
from zhishu.infrastructure.storage.file_store import FileStore


class _FakeEmbeddingProvider:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class _FakeVectorStore:
    def upsert_chunks(self, *, topic_id: str, entities: list[dict]) -> dict:
        return {"collection_name": f"zhishu_{topic_id}", "entity_count": len(entities)}


def test_import_markdown_under_kb_returns_space_and_kb_ids(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="法律", description="")
    kb = store.create_default_kb(space_id=space.space_id)
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: _FakeEmbeddingProvider()
    app.dependency_overrides[get_vector_store] = lambda: _FakeVectorStore()
    client = TestClient(app)

    response = client.post(
        f"/api/kbs/{kb.kb_id}/sources/import",
        json={
            "source_type": "markdown",
            "title": "Law Notes",
            "content": "# Law Notes\n\n法律正文。",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["space_id"] == space.space_id
    assert payload["kb_id"] == kb.kb_id


def test_list_sources_under_space_and_kb(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="法律", description="")
    kb_default = store.create_default_kb(space_id=space.space_id)
    kb_extra = store.create_default_kb(space_id=space.space_id)
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: _FakeEmbeddingProvider()
    app.dependency_overrides[get_vector_store] = lambda: _FakeVectorStore()
    client = TestClient(app)

    first = client.post(
        f"/api/kbs/{kb_default.kb_id}/sources/import",
        json={
            "source_type": "markdown",
            "title": "Law Notes",
            "content": "# Law Notes\n\n法律正文。",
        },
    )
    second = client.post(
        f"/api/kbs/{kb_extra.kb_id}/sources/import",
        json={
            "source_type": "markdown",
            "title": "Case Notes",
            "content": "# Case Notes\n\n案例正文。",
        },
    )

    assert first.status_code == 201
    assert second.status_code == 201

    list_space = client.get(f"/api/spaces/{space.space_id}/sources")
    list_kb = client.get(f"/api/kbs/{kb_default.kb_id}/sources")

    assert list_space.status_code == 200
    assert {item["title"] for item in list_space.json()} == {"Law Notes", "Case Notes"}
    assert list_kb.status_code == 200
    assert [item["title"] for item in list_kb.json()] == ["Law Notes"]
