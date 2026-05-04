import asyncio

from fastapi.responses import FileResponse
from fastapi.testclient import TestClient

from zhishu.api.main import create_app
from zhishu.api.dependencies import (
    get_embedding_provider,
    get_file_store,
    get_pdf_parser,
    get_vector_store,
)
from zhishu.api.routes.sources import get_source_asset
from zhishu.infrastructure.storage.file_store import FileStore


class _FakeEmbeddingProvider:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.deleted_sources: list[tuple[str, str]] = []

    def upsert_chunks(self, *, kb_id: str, entities: list[dict]) -> dict:
        return {"collection_name": f"zhishu_{kb_id}", "entity_count": len(entities)}

    def delete_source(self, *, kb_id: str, source_id: str) -> dict:
        self.deleted_sources.append((kb_id, source_id))
        return {"collection_name": f"zhishu_{kb_id}", "deleted_count": 1}


def _fake_pdf_parser(_path) -> dict:
    return {
        "title": "Uploaded PDF",
        "markdown_body": "# Uploaded PDF\n\n真实 PDF 内容。",
        "blocks": [
            {
                "block_id": "b0001",
                "block_type": "paragraph",
                "text": "真实 PDF 内容。",
                "markdown": "真实 PDF 内容。",
                "section_path": ["Intro"],
            }
        ],
        "metadata": {"parse_backend": "fake", "page_count": 1, "mineru_lang_list": []},
        "parse_mode": "precise",
        "parser_id": "paper",
    }


def _fake_pdf_parser_with_image(_path) -> dict:
    return {
        "title": "Uploaded PDF",
        "markdown_body": "# Uploaded PDF\n\n![Figure](images/fig-1.png)",
        "blocks": [
            {
                "block_id": "b0001",
                "block_type": "image",
                "text": "Figure 1",
                "markdown": "![Figure](images/fig-1.png)",
                "section_path": ["Intro"],
                "asset_refs": ["fig-1.png"],
                "metadata": {"layout_type": "image", "img_path": "images/fig-1.png"},
            }
        ],
        "assets": {
            "fig-1.png": {
                "content_type": "image/png",
                "data_base64": "QUJD",
            }
        },
        "metadata": {"parse_backend": "fake", "page_count": 1, "mineru_lang_list": []},
        "parse_mode": "precise",
        "parser_id": "paper",
    }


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


def test_upload_pdf_under_kb_saves_and_indexes_source(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="论文", description="")
    kb = store.create_default_kb(space_id=space.space_id)
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_pdf_parser] = lambda: _fake_pdf_parser
    app.dependency_overrides[get_embedding_provider] = lambda: _FakeEmbeddingProvider()
    app.dependency_overrides[get_vector_store] = lambda: _FakeVectorStore()
    client = TestClient(app)

    response = client.post(
        f"/api/kbs/{kb.kb_id}/sources/upload-pdf",
        data={"title": "Demo PDF", "parser_id": "paper"},
        files={"file": ("demo.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["space_id"] == space.space_id
    assert payload["kb_id"] == kb.kb_id
    assert payload["source_type"] == "pdf"
    assert payload["metadata"]["page_count"] == "1"
    assert payload["metadata"]["mineru_lang_list"] == "[]"

    source = store.get_source(payload["source_id"])
    assert source is not None
    assert source.uri.startswith("file://")
    assert store.get_chunks(payload["source_id"])


def test_upload_pdf_persists_assets_and_serves_them(tmp_path) -> None:
    from zhishu.application.ingestion.pdf import ingest_pdf_file

    store = FileStore(tmp_path)
    space = store.create_space(name="论文", description="")
    kb = store.create_default_kb(space_id=space.space_id)
    source_id = "src_asset_001"
    pdf_path = tmp_path / "demo.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")

    source, _document, _job = ingest_pdf_file(
        store=store,
        path=pdf_path,
        source_id=source_id,
        topic_id=kb.kb_id,
        parser=_fake_pdf_parser_with_image,
    )
    source.space_id = space.space_id
    store.save_source(source)
    asset_path = store.get_source_asset_path(source_id, "fig-1.png")

    assert asset_path is not None
    assert asset_path.read_bytes() == b"ABC"

    response = asyncio.run(get_source_asset(source_id, "fig-1.png", store))

    assert isinstance(response, FileResponse)
    assert response.path == asset_path


def test_workspace_overview_and_upload_pdf_use_default_kb(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="Workspace", description="demo")
    kb = store.create_default_kb(space_id=space.space_id)
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_pdf_parser] = lambda: _fake_pdf_parser
    app.dependency_overrides[get_embedding_provider] = lambda: _FakeEmbeddingProvider()
    app.dependency_overrides[get_vector_store] = lambda: _FakeVectorStore()
    client = TestClient(app)

    overview = client.get(f"/api/workspaces/{space.space_id}")
    assert overview.status_code == 200
    overview_payload = overview.json()
    assert overview_payload["space"]["space_id"] == space.space_id
    assert overview_payload["space"]["default_kb"]["kb_id"] == kb.kb_id
    assert overview_payload["sources"] == []
    assert overview_payload["sessions"] == []

    upload = client.post(
        f"/api/workspaces/{space.space_id}/sources/upload-pdf",
        data={"title": "Demo PDF", "parser_id": "paper"},
        files={"file": ("demo.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert upload.status_code == 201
    upload_payload = upload.json()
    assert upload_payload["space"]["space_id"] == space.space_id
    assert len(upload_payload["sources"]) == 1
    assert upload_payload["sources"][0]["kb_id"] == kb.kb_id


def test_delete_source_and_space_routes(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="Workspace", description="demo")
    kb = store.create_default_kb(space_id=space.space_id)
    vector_store = _FakeVectorStore()
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_embedding_provider] = lambda: _FakeEmbeddingProvider()
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    client = TestClient(app)

    created = client.post(
        f"/api/kbs/{kb.kb_id}/sources/import",
        json={
            "source_type": "markdown",
            "title": "Law Notes",
            "content": "# Law Notes\n\n法律正文。",
        },
    )
    assert created.status_code == 201
    source_id = created.json()["source_id"]

    deleted_source = client.delete(f"/api/workspaces/{space.space_id}/sources/{source_id}")
    assert deleted_source.status_code == 204
    assert store.get_source(source_id) is None
    assert vector_store.deleted_sources == [(kb.kb_id, source_id)]

    second = client.post(
        f"/api/kbs/{kb.kb_id}/sources/import",
        json={
            "source_type": "markdown",
            "title": "Case Notes",
            "content": "# Case Notes\n\n案例正文。",
        },
    )
    assert second.status_code == 201
    second_source_id = second.json()["source_id"]

    deleted_space = client.delete(f"/api/spaces/{space.space_id}")
    assert deleted_space.status_code == 204
    assert store.get_space(space.space_id) is None
    assert vector_store.deleted_sources == [(kb.kb_id, source_id), (kb.kb_id, second_source_id)]
