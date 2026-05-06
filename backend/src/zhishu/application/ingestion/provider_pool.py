from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import StrEnum
from collections.abc import Mapping

from zhishu.application.ingestion.mineru_errors import classify_mineru_error
from zhishu.core.time import utc_now


class MinerUParseMode(StrEnum):
    PRECISE = "precise"
    LIGHTWEIGHT = "lightweight"


class MinerUProviderStatus(StrEnum):
    ACTIVE = "active"
    EXHAUSTED_TODAY = "exhausted_today"
    COOLDOWN = "cooldown"
    DISABLED = "disabled"
    EXPIRED = "expired"


@dataclass(slots=True)
class MinerUProviderState:
    provider_key_id: str
    token: str
    priority: int
    status: MinerUProviderStatus = MinerUProviderStatus.ACTIVE
    html_parse_available: bool = True
    last_error_code: str | int | None = None
    last_error_message: str | None = None
    used_tasks_today: int = 0
    used_pages_today: int = 0
    last_used_at: str | None = None
    updated_at: str | None = None

    def is_available(self, *, source_kind: str) -> bool:
        if self.status != MinerUProviderStatus.ACTIVE:
            return False
        if source_kind == "html" and not self.html_parse_available:
            return False
        return True


@dataclass(slots=True)
class MinerUProviderSelection:
    mode: MinerUParseMode
    provider: MinerUProviderState | None = None
    requires_confirmation: bool = False


@dataclass(slots=True)
class MinerUProviderPool:
    precise_providers: list[MinerUProviderState] = field(default_factory=list)
    force_lightweight: bool = False

    def select(self, *, source_kind: str) -> MinerUProviderSelection:
        if self.force_lightweight:
            return MinerUProviderSelection(mode=MinerUParseMode.LIGHTWEIGHT)

        for provider in sorted(self.precise_providers, key=lambda item: item.priority):
            if provider.is_available(source_kind=source_kind):
                return MinerUProviderSelection(
                    mode=MinerUParseMode.PRECISE,
                    provider=provider,
                )

        return MinerUProviderSelection(
            mode=MinerUParseMode.PRECISE,
            requires_confirmation=bool(self.precise_providers),
        )

    def get_provider(self, provider_key_id: str) -> MinerUProviderState | None:
        for provider in self.precise_providers:
            if provider.provider_key_id == provider_key_id:
                return provider
        return None

    def apply_error(
        self,
        *,
        provider_key_id: str,
        error_code: str | int | None,
        error_message: str | None,
    ) -> None:
        provider = self.get_provider(provider_key_id)
        if provider is None:
            return

        resolution = classify_mineru_error(error_code)
        provider.last_error_code = error_code
        provider.last_error_message = error_message
        provider.updated_at = utc_now().isoformat()

        if resolution.action.value == "disable_provider":
            provider.status = MinerUProviderStatus.DISABLED
        elif resolution.action.value == "expire_provider":
            provider.status = MinerUProviderStatus.EXPIRED
        elif resolution.action.value == "exhaust_provider_today":
            provider.status = MinerUProviderStatus.EXHAUSTED_TODAY
        elif resolution.action.value == "exhaust_html_capability":
            # HTML 配额不足不代表整个 key 失效，只是不能继续跑 MinerU-HTML。
            provider.html_parse_available = False
        elif resolution.action.value == "retryable":
            provider.status = MinerUProviderStatus.COOLDOWN

    def mark_success(self, *, provider_key_id: str, page_count: int = 0) -> None:
        provider = self.get_provider(provider_key_id)
        if provider is None:
            return
        provider.used_tasks_today += 1
        provider.used_pages_today += max(page_count, 0)
        provider.last_used_at = utc_now().isoformat()
        provider.updated_at = provider.last_used_at
        if provider.status == MinerUProviderStatus.COOLDOWN:
            provider.status = MinerUProviderStatus.ACTIVE


def build_provider_pool_from_env(
    *,
    env: Mapping[str, str] | None = None,
    api_token: str | None = None,
    force_lightweight: bool | None = None,
) -> MinerUProviderPool:
    source = env if env is not None else os.environ
    precise_providers: list[MinerUProviderState] = []

    if api_token:
        precise_providers.append(
            MinerUProviderState(
                provider_key_id="key-1",
                token=api_token.strip(),
                priority=1,
            )
        )
    else:
        numbered_tokens = _collect_numbered_tokens(source)
        if numbered_tokens:
            precise_providers.extend(numbered_tokens)
        else:
            single_token = (source.get("MINERU_API_TOKEN") or "").strip()
            if single_token:
                precise_providers.append(
                    MinerUProviderState(
                        provider_key_id="key-1",
                        token=single_token,
                        priority=1,
                    )
                )

    return MinerUProviderPool(
        precise_providers=precise_providers,
        force_lightweight=_coerce_bool(
            source.get("MINERU_FORCE_LIGHTWEIGHT")
            if force_lightweight is None
            else force_lightweight
        ),
    )


def _collect_numbered_tokens(source: Mapping[str, str]) -> list[MinerUProviderState]:
    providers: list[MinerUProviderState] = []
    for env_name, env_value in sorted(source.items()):
        if not env_name.startswith("MINERU_API_TOKEN_"):
            continue
        suffix = env_name.removeprefix("MINERU_API_TOKEN_")
        if not suffix.isdigit():
            continue
        token = env_value.strip()
        if not token:
            continue
        priority = int(suffix)
        providers.append(
            MinerUProviderState(
                provider_key_id=f"key-{priority}",
                token=token,
                priority=priority,
            )
        )
    return providers


def _coerce_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}
