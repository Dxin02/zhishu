
import pytest
from fastapi.testclient import TestClient
from pathlib import Path

from apps.api.main import create_app
from zhishu.api.dependencies import get_file_store
from zhishu.application.ingestion.source_import import import_source, retry_source_import
from zhishu.domain.jobs import IngestStage
from zhishu.domain.sources import SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


def test_import_markdown_creates_chunked_job_without_changing_legacy_source_status(
    tmp_path,
) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG", description="", tags=[])

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.MARKDOWN,
        title="Hybrid RAG",
        content="# Hybrid RAG\n\n向量检索适合语义召回。",
    )

    assert source.status == SourceStatus.COMPLETED
    assert job.stage == IngestStage.CHUNKED
    assert store.list_jobs(source_id=source.source_id)[0].job_id == job.job_id
    assert store.get_chunks(source.source_id)


def test_import_pdf_uses_mineru_parser_and_saves_chunked_job(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="Paper",
        uri=str(pdf_path),
        pdf_parser=lambda path: {
            "title": "Parsed Paper",
            "markdown_body": "# Parsed Paper\n\nPDF 正文。",
            "blocks": [{"block_type": "paragraph", "text": "PDF 正文。", "page_no": 1}],
        },
    )

    assert source.title == "Parsed Paper"
    assert source.status == SourceStatus.CHUNKED
    assert job.stage == IngestStage.CHUNKED
    assert store.get_job(job.job_id).stage == IngestStage.CHUNKED


def test_import_pdf_defaults_to_ragflow_deepdoc_parser(monkeypatch, tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    calls: list[Path] = []

    def fake_builder():
        def parser(path: Path) -> dict:
            calls.append(path)
            return {
                "title": "DeepDOC Paper",
                "markdown_body": "# DeepDOC Paper\n\n主观能动性。",
                "blocks": [
                    {
                        "block_type": "paragraph",
                        "text": "主观能动性。",
                        "page_no": 1,
                        "metadata": {"position_int": [[1, 1, 2, 3, 4]]},
                    }
                ],
                "metadata": {"parser": "ragflow_deepdoc"},
            }

        return parser

    monkeypatch.setattr(
        "zhishu.application.ingestion.source_import.build_pdf_parser_from_env",
        fake_builder,
    )

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="Paper",
        uri=str(pdf_path),
    )

    assert calls == [pdf_path]
    assert source.metadata["parser"] == "ragflow_deepdoc"
    assert source.status == SourceStatus.CHUNKED
    assert job.stage == IngestStage.CHUNKED


def test_import_pdf_persists_explicit_parser_id_in_source_metadata(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="Paper",
        uri=str(pdf_path),
        parser_id="paper",
        pdf_parser=lambda path: {
            "title": "Parsed Paper",
            "markdown_body": "# Parsed Paper\n\nPDF 正文。",
            "blocks": [{"block_type": "paragraph", "text": "PDF 正文。", "page_no": 1}],
        }
        if path == pdf_path
        else (_ for _ in ()).throw(AssertionError(f"unexpected path: {path}")),
    )

    assert source.metadata["parser_id"] == "paper"
    assert store.get_source(source.source_id).metadata["parser_id"] == "paper"
    assert source.status == SourceStatus.CHUNKED
    assert job.stage == IngestStage.CHUNKED


def test_import_pdf_accepts_percent_encoded_file_uri(tmp_path) -> None:
    store = FileStore(tmp_path / "workspace")
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "中文资料.pdf"
    pdf_path.write_bytes(b"%PDF fake")

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="中文资料",
        uri=pdf_path.resolve().as_uri(),
        pdf_parser=lambda path: {
            "title": "中文资料",
            "markdown_body": "# 中文资料\n\nPDF 正文。",
            "blocks": [{"block_type": "paragraph", "text": "PDF 正文。", "page_no": 1}],
        }
        if path == pdf_path
        else (_ for _ in ()).throw(AssertionError(f"unexpected path: {path}")),
    )

    assert source.title == "中文资料"
    assert source.status == SourceStatus.CHUNKED
    assert job.stage == IngestStage.CHUNKED


def test_failed_import_saves_failed_job_and_retry_reruns_source(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")

    with pytest.raises(RuntimeError):
        import_source(
            store=store,
            topic_id=topic.topic_id,
            source_type=SourceType.PDF,
            title="Paper",
            uri=str(pdf_path),
            pdf_parser=lambda _path: (_ for _ in ()).throw(RuntimeError("mineru down")),
        )

    failed_source = store.list_sources(topic_id=topic.topic_id)[0]
    failed_job = store.list_jobs(source_id=failed_source.source_id)[0]
    assert failed_source.status == SourceStatus.FAILED
    assert failed_job.stage == IngestStage.FAILED
    assert failed_job.last_error == "mineru down"

    retried_source, retried_job = retry_source_import(
        store=store,
        source_id=failed_source.source_id,
        pdf_parser=lambda path: {
            "title": "Recovered",
            "markdown_body": "# Recovered\n\n恢复成功。",
            "blocks": [{"block_type": "paragraph", "text": "恢复成功。", "page_no": 1}],
        },
    )

    assert retried_source.status == SourceStatus.CHUNKED
    assert retried_job.stage == IngestStage.CHUNKED
    assert retried_job.job_id == failed_job.job_id
    assert retried_job.last_error is None


def test_jobs_api_retries_failed_source_synchronously(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.MARKDOWN,
        title="Broken",
        content="# Broken",
    )
    job.stage = IngestStage.FAILED
    job.last_error = "manual failure"
    store.save_job(job)
    source.status = SourceStatus.FAILED
    store.save_source(source)

    response = client.post(f"/api/sources/{source.source_id}/retry")

    assert response.status_code == 200
    assert response.json()["stage"] == "chunked"
    assert store.get_source(source.source_id).status == SourceStatus.COMPLETED


def test_sources_import_request_defaults_parser_id_to_naive(tmp_path, monkeypatch) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    def fake_builder():
        def parser(path: Path) -> dict:
            if path != pdf_path:
                raise AssertionError(f"unexpected path: {path}")
            return {
                "title": "DeepDOC Paper",
                "markdown_body": "# DeepDOC Paper\n\n主观能动性。",
                "blocks": [{"block_type": "paragraph", "text": "主观能动性。", "page_no": 1}],
            }

        return parser

    monkeypatch.setattr(
        "zhishu.application.ingestion.source_import.build_pdf_parser_from_env",
        fake_builder,
    )

    response = client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "pdf",
            "title": "Paper",
            "uri": str(pdf_path),
        },
    )

    assert response.status_code == 201
    assert response.json()["metadata"]["parser_id"] == "naive"
    persisted = store.get_source(response.json()["source_id"])
    assert persisted is not None
    assert persisted.metadata["parser_id"] == "naive"


def test_sources_import_request_persists_explicit_pdf_parser_id(tmp_path, monkeypatch) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    def fake_builder():
        def parser(path: Path) -> dict:
            if path != pdf_path:
                raise AssertionError(f"unexpected path: {path}")
            return {
                "title": "DeepDOC Paper",
                "markdown_body": "# DeepDOC Paper\n\n主观能动性。",
                "blocks": [{"block_type": "paragraph", "text": "主观能动性。", "page_no": 1}],
            }

        return parser

    monkeypatch.setattr(
        "zhishu.application.ingestion.source_import.build_pdf_parser_from_env",
        fake_builder,
    )

    response = client.post(
        "/api/sources/import",
        json={
            "topic_id": topic.topic_id,
            "source_type": "pdf",
            "title": "Paper",
            "uri": str(pdf_path),
            "parser_id": "paper",
        },
    )

    assert response.status_code == 201
    assert response.json()["metadata"]["parser_id"] == "paper"
    persisted = store.get_source(response.json()["source_id"])
    assert persisted is not None
    assert persisted.metadata["parser_id"] == "paper"


def test_retry_returns_clear_reason_for_non_resumable_source(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG", description="", tags=[])
    source, _job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.MARKDOWN,
        title="Done",
        content="# Done",
    )
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    response = client.post(f"/api/sources/{source.source_id}/retry")

    assert response.status_code == 409
    assert "not resumable" in response.json()["detail"]
