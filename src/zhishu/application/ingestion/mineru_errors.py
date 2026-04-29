from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class MinerUErrorAction(StrEnum):
    NONE = "none"
    DISABLE_PROVIDER = "disable_provider"
    EXPIRE_PROVIDER = "expire_provider"
    EXHAUST_PROVIDER_TODAY = "exhaust_provider_today"
    EXHAUST_HTML_CAPABILITY = "exhaust_html_capability"
    RETRYABLE = "retryable"
    FAIL_TASK = "fail_task"


@dataclass(slots=True)
class MinerUErrorResolution:
    action: MinerUErrorAction = MinerUErrorAction.NONE
    retryable: bool = False
    fail_task: bool = False


_TEMPORARY_ERROR_CODES = {
    -10001,
    -60001,
    -60007,
    -60008,
    -60009,
    -60010,
    -60022,
}

_TASK_FAILURE_CODES = {
    -500,
    -10002,
    -60002,
    -60003,
    -60004,
    -60005,
    -60006,
    -60011,
    -60012,
    -60013,
    -60014,
    -60015,
    -60016,
    -60017,
    -60020,
    -60021,
    -30003,
}


def classify_mineru_error(error_code: str | int | None) -> MinerUErrorResolution:
    """按错误码而不是错误文案来驱动 provider 状态。

    这是知枢里很重要的工程判断：错误文案随时会变化，但错误码相对稳定，
    所以后续 key 轮转、fallback、quota 展示都应依赖这里的分类结果。
    """

    if error_code in (None, "", 0, "0"):
        return MinerUErrorResolution()

    if error_code == "A0202":
        return MinerUErrorResolution(action=MinerUErrorAction.DISABLE_PROVIDER)
    if error_code == "A0211":
        return MinerUErrorResolution(action=MinerUErrorAction.EXPIRE_PROVIDER)

    try:
        numeric_code = int(error_code)
    except (TypeError, ValueError):
        return MinerUErrorResolution(
            action=MinerUErrorAction.FAIL_TASK,
            fail_task=True,
        )

    if numeric_code == -60018:
        return MinerUErrorResolution(action=MinerUErrorAction.EXHAUST_PROVIDER_TODAY)
    if numeric_code == -60019:
        return MinerUErrorResolution(action=MinerUErrorAction.EXHAUST_HTML_CAPABILITY)
    if numeric_code in _TEMPORARY_ERROR_CODES:
        return MinerUErrorResolution(
            action=MinerUErrorAction.RETRYABLE,
            retryable=True,
        )
    if numeric_code in _TASK_FAILURE_CODES:
        return MinerUErrorResolution(
            action=MinerUErrorAction.FAIL_TASK,
            fail_task=True,
        )
    return MinerUErrorResolution(
        action=MinerUErrorAction.FAIL_TASK,
        fail_task=True,
    )

