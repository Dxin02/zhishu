from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query, status

from zhishu.api.dependencies import get_file_store
from zhishu.api.schemas import IngestJobResponse
from zhishu.application.ingestion.source_import import retry_source_import
from zhishu.domain.jobs import IngestJob
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["jobs"])


@router.get("/jobs", response_model=list[IngestJobResponse])
async def list_jobs(
    space_id: str | None = Query(default=None),
    kb_id: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    store: FileStore = Depends(get_file_store),
) -> list[IngestJobResponse]:
    return [
        _job_response(job)
        for job in store.list_jobs(space_id=space_id, kb_id=kb_id, source_id=source_id)
    ]


@router.get("/jobs/{job_id}", response_model=IngestJobResponse)
async def get_job(
    job_id: str,
    store: FileStore = Depends(get_file_store),
) -> IngestJobResponse:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return _job_response(job)


@router.post("/jobs/{job_id}/retry", response_model=IngestJobResponse)
@router.post("/jobs/{job_id}/resume", response_model=IngestJobResponse)
async def retry_job(
    job_id: str,
    store: FileStore = Depends(get_file_store),
) -> IngestJobResponse:
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    try:
        _source, retried_job = retry_source_import(store=store, source_id=job.source_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return _job_response(retried_job)


def _job_response(job: IngestJob) -> IngestJobResponse:
    payload = asdict(job)
    payload["stage"] = job.stage.value
    payload["requested_parse_mode"] = job.requested_parse_mode.value
    payload["actual_parse_mode"] = job.actual_parse_mode.value if job.actual_parse_mode else None
    payload["provider_attempts"] = [
        {
            **asdict(attempt),
            "parse_mode": attempt.parse_mode.value,
        }
        for attempt in job.provider_attempts
    ]
    payload["is_resumable"] = job.is_resumable
    return IngestJobResponse(**payload)
