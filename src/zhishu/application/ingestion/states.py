from __future__ import annotations

from enum import StrEnum

from zhishu.domain.jobs import IngestJob, IngestStage


class IngestStateError(RuntimeError):
    """当任务试图执行非法状态跳转时抛出。"""


class IngestResumeAction(StrEnum):
    RERUN_FROM_SOURCE = "rerun_from_source"
    CONFIRM_FALLBACK = "confirm_fallback"
    NOOP = "noop"


_ALLOWED_STAGE_TRANSITIONS: dict[IngestStage, set[IngestStage]] = {
    IngestStage.CREATED: {IngestStage.FETCHED, IngestStage.FAILED},
    IngestStage.FETCHED: {
        IngestStage.PARSED,
        IngestStage.WAITING_FALLBACK_CONFIRMATION,
        IngestStage.FAILED,
    },
    IngestStage.PARSED: {IngestStage.NORMALIZED, IngestStage.FAILED},
    IngestStage.WAITING_FALLBACK_CONFIRMATION: {IngestStage.FETCHED, IngestStage.FAILED},
    IngestStage.NORMALIZED: {IngestStage.CHUNKED, IngestStage.FAILED},
    IngestStage.CHUNKED: {IngestStage.EMBEDDED, IngestStage.INDEXED, IngestStage.FAILED},
    IngestStage.EMBEDDED: {IngestStage.INDEXED, IngestStage.FAILED},
    IngestStage.INDEXED: {IngestStage.SUMMARIZED, IngestStage.CHUNKED, IngestStage.FAILED},
    IngestStage.SUMMARIZED: {IngestStage.COMPLETED, IngestStage.FAILED},
    IngestStage.COMPLETED: set(),
    IngestStage.FAILED: {IngestStage.FETCHED},
}

_UNSET = object()


def transition_job(
    job: IngestJob,
    next_stage: IngestStage,
    *,
    clear_error: bool = False,
    last_error: str | None | object = _UNSET,
) -> IngestJob:
    """推进 ingest job 的阶段。

    这里把合法跳转表写死，是为了避免后续 API/解析器/重试逻辑各自偷偷改状态。
    一旦状态流转有问题，优先在这里收敛，而不是在每个调用方散着修。
    """

    if (
        next_stage != job.stage
        and next_stage not in _ALLOWED_STAGE_TRANSITIONS.get(job.stage, set())
    ):
        raise IngestStateError(
            f"Invalid ingest transition: '{job.stage.value}' -> '{next_stage.value}'"
        )

    job.stage = next_stage
    if clear_error:
        job.last_error = None
    elif last_error is not _UNSET:
        job.last_error = last_error
    return job


def resume_action_for_stage(stage: IngestStage) -> IngestResumeAction:
    if stage == IngestStage.WAITING_FALLBACK_CONFIRMATION:
        return IngestResumeAction.CONFIRM_FALLBACK
    if stage in {
        IngestStage.CREATED,
        IngestStage.FETCHED,
        IngestStage.PARSED,
        IngestStage.FAILED,
    }:
        return IngestResumeAction.RERUN_FROM_SOURCE
    return IngestResumeAction.NOOP
