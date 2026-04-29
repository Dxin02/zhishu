from zhishu.application.ingestion.mineru_errors import MinerUErrorAction, classify_mineru_error
from zhishu.application.ingestion.provider_pool import (
    MinerUParseMode,
    MinerUProviderPool,
    MinerUProviderState,
    MinerUProviderStatus,
)


def test_classify_mineru_error_distinguishes_provider_actions() -> None:
    assert classify_mineru_error("A0202").action == MinerUErrorAction.DISABLE_PROVIDER
    assert classify_mineru_error("A0211").action == MinerUErrorAction.EXPIRE_PROVIDER
    assert classify_mineru_error(-60018).action == MinerUErrorAction.EXHAUST_PROVIDER_TODAY
    assert classify_mineru_error(-60019).action == MinerUErrorAction.EXHAUST_HTML_CAPABILITY


def test_classify_mineru_error_marks_retryable_and_terminal_task_failures() -> None:
    assert classify_mineru_error(-10001).retryable is True
    assert classify_mineru_error(-60009).retryable is True
    assert classify_mineru_error(-60005).fail_task is True
    assert classify_mineru_error(-10002).fail_task is True


def test_provider_pool_selects_next_active_precise_provider() -> None:
    pool = MinerUProviderPool(
        precise_providers=[
            MinerUProviderState(
                provider_key_id="key-1",
                token="token-1",
                priority=1,
                status=MinerUProviderStatus.EXHAUSTED_TODAY,
            ),
            MinerUProviderState(provider_key_id="key-2", token="token-2", priority=2),
            MinerUProviderState(
                provider_key_id="key-3",
                token="token-3",
                priority=3,
                status=MinerUProviderStatus.DISABLED,
            ),
        ]
    )

    selection = pool.select(source_kind="pdf")

    assert selection.mode == MinerUParseMode.PRECISE
    assert selection.provider is not None
    assert selection.provider.provider_key_id == "key-2"
    assert selection.requires_confirmation is False


def test_provider_pool_requests_confirmation_when_no_precise_provider_is_available() -> None:
    pool = MinerUProviderPool(
        precise_providers=[
            MinerUProviderState(
                provider_key_id="key-1",
                token="token-1",
                priority=1,
                status=MinerUProviderStatus.EXHAUSTED_TODAY,
            ),
            MinerUProviderState(
                provider_key_id="key-2",
                token="token-2",
                priority=2,
                status=MinerUProviderStatus.EXPIRED,
            ),
        ]
    )

    selection = pool.select(source_kind="pdf")

    assert selection.mode == MinerUParseMode.PRECISE
    assert selection.provider is None
    assert selection.requires_confirmation is True


def test_provider_pool_force_lightweight_overrides_precise_priority() -> None:
    pool = MinerUProviderPool(
        precise_providers=[
            MinerUProviderState(provider_key_id="key-1", token="token-1", priority=1),
        ],
        force_lightweight=True,
    )

    selection = pool.select(source_kind="pdf")

    assert selection.mode == MinerUParseMode.LIGHTWEIGHT
    assert selection.provider is None
    assert selection.requires_confirmation is False


def test_provider_pool_keeps_provider_active_after_html_quota_is_exhausted() -> None:
    provider = MinerUProviderState(provider_key_id="key-1", token="token-1", priority=1)
    pool = MinerUProviderPool(precise_providers=[provider])

    pool.apply_error(
        provider_key_id="key-1",
        error_code=-60019,
        error_message="html quota exceeded",
    )

    updated = pool.get_provider("key-1")
    assert updated is not None
    assert updated.status == MinerUProviderStatus.ACTIVE
    assert updated.html_parse_available is False
