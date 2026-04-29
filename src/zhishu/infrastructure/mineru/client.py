from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any, Protocol
from zipfile import ZipFile

import httpx

from zhishu.application.ingestion.markdown import normalize_markdown
from zhishu.application.ingestion.mineru_errors import (
    MinerUErrorAction,
    classify_mineru_error,
)
from zhishu.application.ingestion.provider_pool import (
    MinerUParseMode,
    MinerUProviderPool,
    build_provider_pool_from_env,
)
from zhishu.domain.sources import Source, SourceStatus, SourceType


class MinerUClientError(RuntimeError):
    def __init__(self, message: str, *, error_code: str | int | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


class MinerUTransport(Protocol):
    def request(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        content: bytes | None = None,
        timeout: float,
    ) -> dict[str, Any]:
        ...


class HttpxMinerUTransport:
    def request(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        content: bytes | None = None,
        timeout: float,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            response = client.request(
                method,
                url,
                headers=headers,
                json=json_body,
                content=content,
            )
        return {
            "status_code": response.status_code,
            "json": _safe_json(response),
            "text": response.text,
            "content": response.content,
        }


class PreciseMinerUClient:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        transport: MinerUTransport | None = None,
        timeout: float = 120.0,
        poll_interval: float = 2.0,
    ) -> None:
        self.api_root = _normalize_api_root(base_url)
        self.token = token
        self.user_token = os.getenv("MINERU_USER_TOKEN", "").strip() or "zhishu-local"
        self.transport = transport or HttpxMinerUTransport()
        self.timeout = timeout
        self.poll_interval = poll_interval

    def parse_pdf(self, path: Path) -> dict[str, Any]:
        headers = self._headers()
        upload_payload = self._request_json(
            method="POST",
            url=f"{self.api_root}/v4/file-urls/batch",
            headers=headers,
            json_body={
                "enable_formula": True,
                "language": "auto",
                "files": [{"name": Path(path).name, "is_ocr": True}],
            },
        )
        data = _unwrap_data(upload_payload)
        batch_id = str(data.get("batch_id") or "").strip()
        file_urls = list(data.get("file_urls") or [])
        if not batch_id or not file_urls:
            raise MinerUClientError(
                "MinerU precise upload URL response missing batch_id or file_urls"
            )

        self._upload_file(url=str(file_urls[0]), path=path)
        task = self._poll_precise_batch(batch_id=batch_id)
        zip_url = str(task.get("full_zip_url") or "").strip()
        if not zip_url:
            raise MinerUClientError("MinerU precise result missing full_zip_url")

        archive_bytes = self._request_bytes(method="GET", url=zip_url)
        return _parse_precise_zip_payload(
            archive_bytes=archive_bytes,
            parser_name="mineru_precise",
            source_name=Path(path).stem,
        )

    def _poll_precise_batch(self, *, batch_id: str) -> dict[str, Any]:
        deadline = time.monotonic() + self.timeout
        last_state = "unknown"
        while time.monotonic() <= deadline:
            payload = self._request_json(
                method="GET",
                url=f"{self.api_root}/v4/extract-results/batch/{batch_id}",
                headers=self._headers(),
            )
            data = _unwrap_data(payload)
            task = _select_precise_result(data)
            state = str(task.get("state") or "").strip().lower()
            last_state = state or last_state
            if state in {"done", "success", "completed"}:
                return task
            if state in {"failed", "error"}:
                raise MinerUClientError(
                    str(
                        task.get("err_msg")
                        or task.get("message")
                        or "MinerU precise parse failed"
                    ),
                    error_code=task.get("err_code") or task.get("code"),
                )
            if self.poll_interval > 0:
                time.sleep(self.poll_interval)
        raise MinerUClientError(
            f"MinerU precise polling timed out after {self.timeout:.0f}s (last_state={last_state})"
        )

    def _request_json(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = self.transport.request(
            method=method,
            url=url,
            headers=headers,
            json_body=json_body,
            content=None,
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)
        payload = dict(response.get("json") or {})
        _raise_for_error_payload(payload)
        return payload

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "token": self.user_token,
        }

    def _request_bytes(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> bytes:
        response = self.transport.request(
            method=method,
            url=url,
            headers=headers,
            json_body=None,
            content=None,
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)
        content = response.get("content")
        if not isinstance(content, bytes):
            raise MinerUClientError(f"MinerU response from '{url}' did not contain bytes payload")
        return content

    def _upload_file(self, *, url: str, path: Path) -> None:
        response = self.transport.request(
            method="PUT",
            url=url,
            headers=None,
            json_body=None,
            content=Path(path).read_bytes(),
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)


class LightweightMinerUClient:
    def __init__(
        self,
        *,
        base_url: str,
        transport: MinerUTransport | None = None,
        timeout: float = 120.0,
        poll_interval: float = 2.0,
    ) -> None:
        self.api_root = _normalize_api_root(base_url)
        self.transport = transport or HttpxMinerUTransport()
        self.timeout = timeout
        self.poll_interval = poll_interval

    def parse_pdf(self, path: Path) -> dict[str, Any]:
        create_payload = self._request_json(
            method="POST",
            url=f"{self.api_root}/v1/agent/parse/file",
            json_body={"name": Path(path).name},
        )
        data = _unwrap_data(create_payload)
        task_id = str(data.get("task_id") or "").strip()
        upload_url = str(data.get("file_url") or "").strip()
        if not task_id or not upload_url:
            raise MinerUClientError(
                "MinerU lightweight upload response missing task_id or file_url"
            )

        self._upload_file(url=upload_url, path=path)
        result = self._poll_task(task_id=task_id)
        markdown_url = str(result.get("markdown_url") or "").strip()
        if not markdown_url:
            raise MinerUClientError("MinerU lightweight result missing markdown_url")

        markdown_body = self._request_text(method="GET", url=markdown_url)
        return _parse_markdown_payload(
            markdown_body=markdown_body,
            parser_name="mineru_lightweight",
            source_name=Path(path).stem,
        )

    def _poll_task(self, *, task_id: str) -> dict[str, Any]:
        deadline = time.monotonic() + self.timeout
        last_state = "unknown"
        while time.monotonic() <= deadline:
            payload = self._request_json(
                method="GET",
                url=f"{self.api_root}/v1/agent/parse/task/{task_id}",
            )
            data = _unwrap_data(payload)
            state = str(data.get("state") or "").strip().lower()
            last_state = state or last_state
            if state in {"done", "success", "completed"}:
                return data
            if state in {"failed", "error"}:
                raise MinerUClientError(
                    str(
                        data.get("err_msg")
                        or data.get("message")
                        or "MinerU lightweight parse failed"
                    ),
                    error_code=data.get("err_code") or data.get("code"),
                )
            if self.poll_interval > 0:
                time.sleep(self.poll_interval)
        raise MinerUClientError(
            "MinerU lightweight polling timed out after "
            f"{self.timeout:.0f}s (last_state={last_state})"
        )

    def _request_json(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = self.transport.request(
            method=method,
            url=url,
            headers=headers,
            json_body=json_body,
            content=None,
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)
        payload = dict(response.get("json") or {})
        _raise_for_error_payload(payload)
        return payload

    def _request_text(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> str:
        response = self.transport.request(
            method=method,
            url=url,
            headers=headers,
            json_body=None,
            content=None,
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)
        text = response.get("text")
        if not isinstance(text, str):
            raise MinerUClientError(f"MinerU response from '{url}' did not contain text payload")
        return text

    def _upload_file(self, *, url: str, path: Path) -> None:
        response = self.transport.request(
            method="PUT",
            url=url,
            headers=None,
            json_body=None,
            content=Path(path).read_bytes(),
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)


class MinerUOrchestrator:
    def __init__(
        self,
        *,
        pool: MinerUProviderPool | None = None,
        precise_client_factory: Callable[[str], PreciseMinerUClient] | None = None,
        lightweight_client: LightweightMinerUClient | None = None,
    ) -> None:
        self.pool = pool or build_provider_pool_from_env()
        base_url = os.getenv("MINERU_BASE_URL", "https://mineru.net")
        self.precise_client_factory = precise_client_factory or (
            lambda token: PreciseMinerUClient(base_url=base_url, token=token)
        )
        self.lightweight_client = lightweight_client or LightweightMinerUClient(base_url=base_url)

    def parse_pdf(self, path: Path) -> dict[str, Any]:
        selection = self.pool.select(source_kind="pdf")
        if selection.mode == MinerUParseMode.LIGHTWEIGHT:
            return self._parse_lightweight(path)
        if selection.provider is None and not self.pool.precise_providers:
            return self._parse_lightweight(path)
        if selection.requires_confirmation:
            raise MinerUClientError(
                "MinerU precise providers unavailable; lightweight fallback requires confirmation"
            )

        last_error: MinerUClientError | None = None
        for provider in sorted(self.pool.precise_providers, key=lambda item: item.priority):
            if not provider.is_available(source_kind="pdf"):
                continue
            try:
                result = self.precise_client_factory(provider.token).parse_pdf(path)
            except MinerUClientError as exc:
                last_error = exc
                self.pool.apply_error(
                    provider_key_id=provider.provider_key_id,
                    error_code=exc.error_code,
                    error_message=str(exc),
                )
                if _can_try_next_provider(exc.error_code):
                    continue
                raise
            self.pool.mark_success(
                provider_key_id=provider.provider_key_id,
                page_count=int(result.get("metadata", {}).get("page_count", 0) or 0),
            )
            return {
                **result,
                "parse_mode": "precise",
                "provider_key_id": provider.provider_key_id,
            }

        if last_error is not None:
            raise last_error
        raise MinerUClientError("No available MinerU precise provider")

    def _parse_lightweight(self, path: Path) -> dict[str, Any]:
        result = self.lightweight_client.parse_pdf(path)
        return {**result, "parse_mode": "lightweight", "provider_key_id": None}


def build_mineru_parser_from_env() -> Callable[[Path], dict[str, Any]]:
    return MinerUOrchestrator().parse_pdf


def _safe_json(response: httpx.Response) -> dict[str, Any] | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    if isinstance(payload, dict):
        return payload
    return None


def _normalize_api_root(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/api"):
        return normalized
    return f"{normalized}/api"


def _unwrap_data(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if isinstance(data, dict):
        return data
    return {}


def _select_precise_result(data: dict[str, Any]) -> dict[str, Any]:
    extract_result = list(data.get("extract_result") or [])
    if not extract_result:
        return data
    first = extract_result[0]
    if not isinstance(first, dict):
        raise MinerUClientError("MinerU precise result item has invalid format")
    return first


def _raise_for_http_status(response: dict[str, Any], *, url: str) -> None:
    status_code = int(response.get("status_code") or 0)
    if 200 <= status_code < 300:
        return
    payload = response.get("json") or {}
    if isinstance(payload, dict):
        error_code = payload.get("error_code", payload.get("code"))
        message = str(payload.get("message") or payload.get("msg") or f"HTTP {status_code}")
        raise MinerUClientError(message, error_code=error_code)
    raise MinerUClientError(f"MinerU HTTP request failed ({status_code}) for '{url}'")


def _raise_for_error_payload(payload: dict[str, Any]) -> None:
    error_code = payload.get("error_code", payload.get("code"))
    if error_code in (None, "", 0, "0"):
        return
    message = str(
        payload.get("message")
        or payload.get("msg")
        or payload.get("error")
        or f"MinerU error {error_code}"
    )
    raise MinerUClientError(message, error_code=error_code)


def _parse_precise_zip_payload(
    *,
    archive_bytes: bytes,
    parser_name: str,
    source_name: str,
) -> dict[str, Any]:
    with ZipFile(BytesIO(archive_bytes)) as archive:
        markdown_body = archive.read(_find_zip_member(archive, suffix="full.md")).decode("utf-8")
        content_list_name = _find_optional_zip_member(
            archive,
            suffixes=("content_list.json", "content_list_v2.json"),
        )
        if content_list_name is not None:
            content_list = json.loads(archive.read(content_list_name).decode("utf-8"))
            blocks = _blocks_from_content_list(content_list)
        else:
            blocks = _blocks_from_markdown(markdown_body=markdown_body, source_name=source_name)

    metadata = {
        "parser": parser_name,
        "page_count": _page_count_from_blocks(blocks),
    }
    return {
        "title": _infer_title(markdown_body=markdown_body, source_name=source_name),
        "markdown_body": markdown_body,
        "blocks": blocks,
        "metadata": metadata,
    }


def _parse_markdown_payload(
    *,
    markdown_body: str,
    parser_name: str,
    source_name: str,
) -> dict[str, Any]:
    blocks = _blocks_from_markdown(markdown_body=markdown_body, source_name=source_name)
    return {
        "title": _infer_title(markdown_body=markdown_body, source_name=source_name),
        "markdown_body": markdown_body,
        "blocks": blocks,
        "metadata": {"parser": parser_name},
    }


def _find_zip_member(archive: ZipFile, *, suffix: str) -> str:
    for name in archive.namelist():
        if name.endswith(suffix):
            return name
    raise MinerUClientError(f"MinerU archive missing '{suffix}'")


def _find_optional_zip_member(archive: ZipFile, *, suffixes: tuple[str, ...]) -> str | None:
    for name in archive.namelist():
        if name.endswith(suffixes):
            return name
    return None


def _blocks_from_content_list(content_list: Any) -> list[dict[str, Any]]:
    if not isinstance(content_list, list):
        raise MinerUClientError("MinerU content_list.json has invalid format")

    blocks: list[dict[str, Any]] = []
    heading_stack: list[tuple[int, str]] = []
    block_index = 1
    for item in content_list:
        if not isinstance(item, dict):
            continue
        text = _extract_content_list_text(item)
        if not text:
            continue
        level = _extract_heading_level(item)
        if level is not None:
            heading_stack = [
                (old_level, old_title)
                for old_level, old_title in heading_stack
                if old_level < level
            ]
            heading_stack.append((level, text))
            block_type = "heading"
            markdown = f"{'#' * level} {text}"
        else:
            block_type = "paragraph"
            markdown = text

        if "page_idx" in item:
            page_no = _coerce_page_index(item.get("page_idx"))
        else:
            page_no = _coerce_page_no(item.get("page_no"))
        blocks.append(
            {
                "block_id": f"b{block_index:04d}",
                "block_type": block_type,
                "text": text,
                "markdown": markdown,
                "page_no": page_no,
                "section_path": [title for _, title in heading_stack],
                "asset_refs": [],
            }
        )
        block_index += 1
    return blocks


def _blocks_from_markdown(*, markdown_body: str, source_name: str) -> list[dict[str, Any]]:
    source = Source(
        source_id="source_tmp",
        topic_id="topic_tmp",
        source_type=SourceType.MARKDOWN,
        title=source_name,
        uri="memory://mineru.md",
        status=SourceStatus.CREATED,
    )
    document = normalize_markdown(source=source, content=markdown_body)
    return [
        {
            "block_id": block.block_id,
            "block_type": block.block_type,
            "text": block.text,
            "markdown": block.markdown,
            "page_no": block.page_no,
            "section_path": block.section_path,
            "asset_refs": block.asset_refs,
        }
        for block in document.blocks
    ]


def _extract_content_list_text(item: dict[str, Any]) -> str:
    for key in ("text", "md", "markdown", "content"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _extract_heading_level(item: dict[str, Any]) -> int | None:
    raw_level = item.get("text_level")
    if raw_level in (None, "", 0, "0"):
        return None
    try:
        level = int(raw_level)
    except (TypeError, ValueError):
        return None
    if level <= 0:
        return None
    return min(level, 6)


def _coerce_page_no(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        page_no = int(value)
    except (TypeError, ValueError):
        return None
    if page_no <= 0:
        return None
    return page_no


def _coerce_page_index(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        page_index = int(value)
    except (TypeError, ValueError):
        return None
    if page_index < 0:
        return None
    return page_index + 1


def _page_count_from_blocks(blocks: list[dict[str, Any]]) -> int:
    pages = [page_no for block in blocks if (page_no := block.get("page_no"))]
    return max(pages, default=0)


def _infer_title(*, markdown_body: str, source_name: str) -> str:
    for line in markdown_body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip() or source_name
    return source_name


def _can_try_next_provider(error_code: str | int | None) -> bool:
    resolution = classify_mineru_error(error_code)
    return resolution.action in {
        MinerUErrorAction.DISABLE_PROVIDER,
        MinerUErrorAction.EXPIRE_PROVIDER,
        MinerUErrorAction.EXHAUST_PROVIDER_TODAY,
        MinerUErrorAction.EXHAUST_HTML_CAPABILITY,
        MinerUErrorAction.RETRYABLE,
    }
