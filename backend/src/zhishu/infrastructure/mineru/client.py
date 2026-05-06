from __future__ import annotations

import json
import os
import time
import base64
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
        data: dict[str, str] | None = None,
        files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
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
        data: dict[str, str] | None = None,
        files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
        content: bytes | None = None,
        timeout: float,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            response = client.request(
                method,
                url,
                headers=headers,
                json=json_body,
                data=data,
                files=files,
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
        user_token: str | None = None,
        transport: MinerUTransport | None = None,
        timeout: float = 120.0,
        poll_interval: float = 2.0,
    ) -> None:
        self.api_root = _normalize_api_root(base_url)
        self.token = token
        self.user_token = (user_token or "").strip() or "zhishu-local"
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
            data=None,
            files=None,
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
            data=None,
            files=None,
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
            data=None,
            files=None,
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
            data=None,
            files=None,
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
            data=None,
            files=None,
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
            data=None,
            files=None,
            content=Path(path).read_bytes(),
            timeout=self.timeout,
        )
        _raise_for_http_status(response, url=url)


class LocalMinerUServiceClient:
    def __init__(
        self,
        *,
        base_url: str,
        transport: MinerUTransport | None = None,
        timeout: float = 120.0,
        backend: str = "hybrid-auto-engine",
        lang_list: list[str] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.transport = transport or HttpxMinerUTransport()
        self.timeout = timeout
        self.backend = backend
        self.lang_list = list(lang_list or [])

    def parse_pdf(self, path: Path) -> dict[str, Any]:
        url = f"{self.base_url}/file_parse"
        data = {
            "backend": self.backend,
            "return_md": "true",
            "return_content_list": "true",
            "return_images": "true",
        }
        if self.lang_list:
            data["lang_list"] = ",".join(self.lang_list)
        try:
            response = self.transport.request(
                method="POST",
                url=url,
                headers=None,
                json_body=None,
                data=data,
                files=[
                    (
                        "files",
                        (
                            Path(path).name,
                            Path(path).read_bytes(),
                            "application/pdf",
                        ),
                    )
                ],
                content=None,
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise MinerUClientError(
                _local_service_unavailable_message(
                    base_url=self.base_url,
                    backend=self.backend,
                    detail=str(exc),
                )
            ) from exc
        try:
            _raise_for_http_status(response, url=url)
        except MinerUClientError as exc:
            raise MinerUClientError(
                _local_service_http_error_message(
                    base_url=self.base_url,
                    backend=self.backend,
                    detail=str(exc),
                ),
                error_code=exc.error_code,
            ) from exc
        payload = dict(response.get("json") or {})
        return _parse_local_service_payload(
            payload=payload,
            source_name=Path(path).stem,
            backend=self.backend,
            lang_list=self.lang_list,
        )


class MinerUOrchestrator:
    def __init__(
        self,
        *,
        base_url: str | None = None,
        pool: MinerUProviderPool | None = None,
        precise_client_factory: Callable[[str], PreciseMinerUClient] | None = None,
        lightweight_client: LightweightMinerUClient | None = None,
    ) -> None:
        self.pool = pool or build_provider_pool_from_env()
        resolved_base_url = (base_url or "").strip() or "https://mineru.net"
        self.precise_client_factory = precise_client_factory or (
            lambda token: PreciseMinerUClient(base_url=resolved_base_url, token=token)
        )
        self.lightweight_client = lightweight_client or LightweightMinerUClient(base_url=resolved_base_url)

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


def build_mineru_parser_from_env(
    env: dict[str, str] | None = None,
) -> Callable[[Path], dict[str, Any]]:
    source = env if env is not None else os.environ
    base_url = (
        source.get("ZHISHU_MINERU_API_BASE_URL")
        or source.get("MINERU_BASE_URL")
        or "https://mineru.net"
    )
    api_token = (
        source.get("ZHISHU_MINERU_API_TOKEN")
        or source.get("MINERU_API_TOKEN")
        or None
    )
    force_lightweight = (
        source.get("ZHISHU_MINERU_FORCE_LIGHTWEIGHT")
        or source.get("MINERU_FORCE_LIGHTWEIGHT")
        or None
    )
    pool = build_provider_pool_from_env(
        env=source,
        api_token=api_token,
        force_lightweight=force_lightweight,
    )
    user_token = (source.get("MINERU_USER_TOKEN") or "").strip() or None
    return MinerUOrchestrator(
        base_url=base_url,
        pool=pool,
        precise_client_factory=lambda token: PreciseMinerUClient(
            base_url=base_url,
            token=token,
            user_token=user_token,
        ),
        lightweight_client=LightweightMinerUClient(base_url=base_url),
    ).parse_pdf


def build_local_mineru_service_parser_from_env(
    env: dict[str, str] | None = None,
) -> Callable[[Path], dict[str, Any]]:
    source = env if env is not None else os.environ
    base_url = (
        source.get("ZHISHU_MINERU_LOCAL_SERVICE_URL")
        or source.get("MINERU_LOCAL_SERVICE_URL")
        or "http://127.0.0.1:8001"
    )
    backend = source.get("ZHISHU_MINERU_LOCAL_BACKEND", "hybrid-auto-engine")
    raw_lang_list = source.get("ZHISHU_MINERU_LOCAL_LANG_LIST", "")
    lang_list = [item.strip() for item in raw_lang_list.split(",") if item.strip()]
    return LocalMinerUServiceClient(
        base_url=base_url,
        backend=backend,
        lang_list=lang_list,
    ).parse_pdf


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


def _local_service_unavailable_message(
    *,
    base_url: str,
    backend: str,
    detail: str,
) -> str:
    return (
        f"MinerU local service is unavailable at '{base_url}'. "
        f"Check '{base_url}/health', start 'mineru-api' locally, or switch "
        "ZHISHU_PDF_PARSER_BACKEND=mineru_cloud_api and configure "
        "ZHISHU_MINERU_API_TOKEN. "
        f"Current MinerU backend='{backend}'. Detail: {detail}"
    )


def _local_service_http_error_message(
    *,
    base_url: str,
    backend: str,
    detail: str,
) -> str:
    return (
        f"MinerU local service request failed at '{base_url}'. "
        f"Check '{base_url}/health' and confirm the service supports '/file_parse', "
        "or switch ZHISHU_PDF_PARSER_BACKEND=mineru_cloud_api explicitly. "
        f"Current MinerU backend='{backend}'. Detail: {detail}"
    )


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
        assets = _extract_zip_assets(archive)

    metadata = {
        "parser": parser_name,
        "page_count": _page_count_from_blocks(blocks),
    }
    return {
        "title": _infer_title(markdown_body=markdown_body, source_name=source_name),
        "markdown_body": markdown_body,
        "blocks": blocks,
        "assets": assets,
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


def _parse_local_service_payload(
    *,
    payload: dict[str, Any],
    source_name: str,
    backend: str,
    lang_list: list[str],
) -> dict[str, Any]:
    result_item = _extract_single_local_service_result(payload)
    markdown_body = str(result_item.get("md_content") or "").strip()
    if not markdown_body:
        raise MinerUClientError("MinerU local service result missing md_content")

    raw_content_list = result_item.get("content_list")
    if isinstance(raw_content_list, str):
        content_list = json.loads(raw_content_list)
    else:
        content_list = raw_content_list
    if not isinstance(content_list, list):
        raise MinerUClientError("MinerU local service result missing content_list")

    images = _extract_local_service_images(result_item)
    blocks = _blocks_from_local_service_content_list(content_list, images=images)
    return {
        "title": _infer_title(markdown_body=markdown_body, source_name=source_name),
        "markdown_body": markdown_body,
        "blocks": blocks,
        "assets": _normalize_local_service_assets(images),
        "metadata": {
            "parser": "mineru_local_service",
            "parser_backend": "mineru-local-service",
            "mineru_backend": backend,
            "mineru_lang_list": list(lang_list),
            "page_count": _page_count_from_blocks(blocks),
        },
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


def _extract_zip_assets(archive: ZipFile) -> dict[str, dict[str, str]]:
    assets: dict[str, dict[str, str]] = {}
    for name in archive.namelist():
        normalized = name.strip()
        if not normalized or normalized.endswith("/"):
            continue
        if "/images/" not in normalized and not normalized.startswith("images/"):
            continue
        data = archive.read(name)
        asset_ref = Path(normalized).name
        content_type = _guess_asset_content_type(asset_ref)
        assets[asset_ref] = {
            "content_type": content_type,
            "data_base64": base64.b64encode(data).decode("ascii"),
        }
    return assets


def _normalize_local_service_assets(images: dict[str, Any]) -> dict[str, dict[str, str]]:
    assets: dict[str, dict[str, str]] = {}
    for asset_ref, payload in images.items():
        if not isinstance(asset_ref, str) or not asset_ref.strip():
            continue
        if not isinstance(payload, str) or not payload.strip():
            continue
        content_type, data_base64 = _split_data_url(payload)
        assets[Path(asset_ref).name] = {
            "content_type": content_type,
            "data_base64": data_base64,
        }
    return assets


def _split_data_url(payload: str) -> tuple[str, str]:
    if payload.startswith("data:") and ";base64," in payload:
        header, data_base64 = payload.split(";base64,", 1)
        return header.removeprefix("data:"), data_base64.strip()
    return "application/octet-stream", payload.strip()


def _guess_asset_content_type(asset_ref: str) -> str:
    suffix = Path(asset_ref).suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
    }.get(suffix, "application/octet-stream")


def _extract_single_local_service_result(payload: dict[str, Any]) -> dict[str, Any]:
    results = payload.get("results")
    if not isinstance(results, dict) or not results:
        raise MinerUClientError("MinerU local service response missing results")
    first = next(iter(results.values()))
    if not isinstance(first, dict):
        raise MinerUClientError("MinerU local service result has invalid format")
    return first


def _extract_local_service_images(result_item: dict[str, Any]) -> dict[str, Any]:
    if "images" not in result_item:
        raise MinerUClientError("MinerU local service result missing images")
    images = result_item.get("images")
    if not isinstance(images, dict):
        raise MinerUClientError("MinerU local service result has invalid images payload")
    return images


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


def _blocks_from_local_service_content_list(
    content_list: list[dict[str, Any]],
    *,
    images: dict[str, Any],
) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    heading_stack: list[tuple[int, str]] = []
    for item in content_list:
        if not isinstance(item, dict):
            continue
        item_type = str(item.get("type") or "").strip().lower()
        level = _extract_heading_level(item)
        page_no = (
            _coerce_page_index(item.get("page_idx"))
            if "page_idx" in item
            else _coerce_page_no(item.get("page_no"))
        )
        asset_ref = _resolve_local_service_asset_ref(item, images=images)
        if item_type in {"image", "figure"}:
            text = _extract_local_service_block_text(item, item_type=item_type)
            blocks.append(
                {
                    "block_id": f"b{len(blocks) + 1:04d}",
                    "block_type": "figure" if item_type == "figure" else "image",
                    "text": text,
                    "markdown": text or ("**Figure**" if item_type == "figure" else ""),
                    "page_no": page_no,
                    "section_path": [title for _, title in heading_stack],
                    "asset_refs": [asset_ref] if asset_ref else [],
                    "metadata": _local_service_block_metadata(item),
                }
            )
            continue

        text = _extract_local_service_block_text(item, item_type=item_type)
        if not text:
            continue
        if level is not None:
            heading_stack = [
                (old_level, old_title)
                for old_level, old_title in heading_stack
                if old_level < level
            ]
            heading_stack.append((level, text))
            block_type = "heading"
            markdown = f"{'#' * level} {text}"
        elif item_type == "table":
            block_type = "table"
            markdown = text
        elif item_type == "chart":
            block_type = "chart"
            markdown = text
        elif item_type == "equation":
            block_type = "equation"
            markdown = text
        elif item_type in {
            "list",
            "code",
            "ref_text",
            "aside_text",
            "header",
            "footer",
            "page_number",
        }:
            block_type = item_type
            markdown = text
        else:
            block_type = "paragraph"
            markdown = text
        blocks.append(
            {
                "block_id": f"b{len(blocks) + 1:04d}",
                "block_type": block_type,
                "text": text,
                "markdown": markdown,
                "page_no": page_no,
                "section_path": [title for _, title in heading_stack],
                "asset_refs": [asset_ref] if asset_ref else [],
                "metadata": _local_service_block_metadata(item),
            }
        )
    return blocks


def _blocks_from_markdown(*, markdown_body: str, source_name: str) -> list[dict[str, Any]]:
    source = Source(
        source_id="source_tmp",
        kb_id="kb_tmp",
        space_id="space_tmp",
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


def _extract_local_service_block_text(item: dict[str, Any], *, item_type: str) -> str:
    if item_type == "table":
        table_body = item.get("table_body")
        if isinstance(table_body, str) and table_body.strip():
            return table_body.strip()
    if item_type == "chart":
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
    if item_type == "equation":
        for key in ("text", "latex", "content"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return _extract_content_list_text(item)


def _resolve_local_service_asset_ref(item: dict[str, Any], *, images: dict[str, Any]) -> str | None:
    img_path = str(item.get("img_path") or item.get("image_path") or "").strip()
    if not img_path:
        return None
    asset_ref = Path(img_path).name
    if asset_ref in images:
        return asset_ref
    return asset_ref or None


def _local_service_block_metadata(item: dict[str, Any]) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "layout_type": str(item.get("type") or "").strip().lower(),
        "raw_item": dict(item),
    }
    bbox = item.get("bbox")
    if isinstance(bbox, list):
        metadata["bbox"] = list(bbox)
    for key in (
        "img_path",
        "table_body",
        "table_caption",
        "table_footnote",
        "html",
        "latex",
    ):
        if key in item:
            metadata[key] = item.get(key)
    level = _extract_heading_level(item)
    if level is not None:
        metadata["text_level"] = level
    return metadata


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
