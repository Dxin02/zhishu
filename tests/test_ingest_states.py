import pytest

from zhishu.application.ingestion.states import (
    IngestResumeAction,
    IngestStateError,
    resume_action_for_stage,
    transition_job,
)
from zhishu.domain.jobs import IngestJob, IngestStage


def test_transition_job_allows_retry_from_failed_to_fetched() -> None:
    job = IngestJob(
        job_id="job_001",
        source_id="src_001",
        topic_id="topic_001",
        stage=IngestStage.FAILED,
        last_error="temporary failure",
    )

    transition_job(job, IngestStage.FETCHED, clear_error=True)

    assert job.stage == IngestStage.FETCHED
    assert job.last_error is None


def test_transition_job_rejects_invalid_stage_jump() -> None:
    job = IngestJob(
        job_id="job_002",
        source_id="src_002",
        topic_id="topic_002",
        stage=IngestStage.CREATED,
    )

    with pytest.raises(IngestStateError, match="Invalid ingest transition"):
        transition_job(job, IngestStage.NORMALIZED)


def test_resume_action_for_stage_requires_confirmation_for_waiting_job() -> None:
    assert (
        resume_action_for_stage(IngestStage.WAITING_FALLBACK_CONFIRMATION)
        == IngestResumeAction.CONFIRM_FALLBACK
    )
    assert resume_action_for_stage(IngestStage.FAILED) == IngestResumeAction.RERUN_FROM_SOURCE
    assert resume_action_for_stage(IngestStage.NORMALIZED) == IngestResumeAction.NOOP

