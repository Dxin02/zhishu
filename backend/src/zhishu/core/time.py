from datetime import UTC, datetime


def utc_now() -> datetime:
    """统一生成带时区的 UTC 时间。

    不直接使用 `datetime.utcnow()`，因为它返回 naive datetime，后续做 API 序列化、
    跨时区展示和任务恢复时容易产生歧义。
    """

    return datetime.now(UTC)

