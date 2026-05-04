from fastapi.testclient import TestClient

from zhishu.api.main import create_app
from zhishu.api.dependencies import get_file_store
from zhishu.domain.jobs import IngestJob, IngestStage
from zhishu.infrastructure.storage.file_store import FileStore


def test_jobs_api_lists_jobs_with_filters(tmp_path) -> None:
    store = FileStore(tmp_path)
    store.save_job(
        IngestJob(
            job_id="job_001",
            source_id="src_001",
            topic_id="topic_001",
            stage=IngestStage.FAILED,
            last_error="network error",
        )
    )
    store.save_job(
        IngestJob(
            job_id="job_002",
            source_id="src_002",
            topic_id="topic_002",
            stage=IngestStage.COMPLETED,
        )
    )
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    response = client.get("/api/jobs", params={"topic_id": "topic_001"})

    assert response.status_code == 200
    assert response.json()[0]["job_id"] == "job_001"
    assert response.json()[0]["stage"] == "failed"
    assert response.json()[0]["last_error"] == "network error"


def test_jobs_api_returns_job_detail(tmp_path) -> None:
    store = FileStore(tmp_path)
    store.save_job(
        IngestJob(
            job_id="job_001",
            source_id="src_001",
            topic_id="topic_001",
            stage=IngestStage.NORMALIZED,
        )
    )
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    client = TestClient(app)

    response = client.get("/api/jobs/job_001")

    assert response.status_code == 200
    assert response.json()["is_resumable"] is True

