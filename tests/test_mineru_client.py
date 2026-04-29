from __future__ import annotations

from io import BytesIO
from zipfile import ZipFile

import pytest

from zhishu.application.ingestion.provider_pool import MinerUProviderPool, MinerUProviderState
from zhishu.infrastructure.mineru.client import (
    LightweightMinerUClient,
    MinerUClientError,
    MinerUOrchestrator,
    PreciseMinerUClient,
)


class FakeTransport:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = responses
        self.calls: list[dict] = []

    def request(self, **kwargs) -> dict:
        self.calls.append(kwargs)
        return self.responses.pop(0)


def test_precise_client_runs_batch_upload_poll_and_zip_download(tmp_path) -> None:
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    transport = FakeTransport(
        [
            {
                "status_code": 200,
                "json": {
                    "code": 0,
                    "data": {
                        "batch_id": "batch-001",
                        "file_urls": ["https://upload.example/paper.pdf"],
                    },
                },
            },
            {"status_code": 200},
            {
                "status_code": 200,
                "json": {
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"file_name": "paper.pdf", "state": "running"},
                        ]
                    },
                },
            },
            {
                "status_code": 200,
                "json": {
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {
                                "file_name": "paper.pdf",
                                "state": "done",
                                "full_zip_url": "https://download.example/paper.zip",
                            }
                        ]
                    },
                },
            },
            {
                "status_code": 200,
                "content": _build_precise_zip_bytes(),
            },
        ]
    )
    client = PreciseMinerUClient(
        base_url="https://mineru.example",
        token="token-a",
        transport=transport,
        timeout=5.0,
        poll_interval=0.0,
    )

    result = client.parse_pdf(pdf_path)

    assert result["markdown_body"].startswith("# Agent Paper")
    assert result["metadata"]["parser"] == "mineru_precise"
    assert result["metadata"]["page_count"] == 2
    assert [block["page_no"] for block in result["blocks"]] == [1, 1, 2]
    assert result["blocks"][1]["section_path"] == ["Agent Paper"]
    assert transport.calls[0]["url"] == "https://mineru.example/api/v4/file-urls/batch"
    assert transport.calls[0]["headers"]["Authorization"] == "Bearer token-a"
    assert transport.calls[0]["headers"]["token"] == "zhishu-local"
    assert transport.calls[1]["method"] == "PUT"
    assert transport.calls[1]["url"] == "https://upload.example/paper.pdf"
    assert transport.calls[1]["headers"] is None
    assert transport.calls[2]["url"] == "https://mineru.example/api/v4/extract-results/batch/batch-001"
    assert transport.calls[2]["headers"]["token"] == "zhishu-local"
    assert transport.calls[4]["url"] == "https://download.example/paper.zip"


def test_precise_client_raises_task_error_from_batch_poll(tmp_path) -> None:
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    client = PreciseMinerUClient(
        base_url="https://mineru.example",
        token="bad-token",
        transport=FakeTransport(
            [
                {
                    "status_code": 200,
                    "json": {
                        "code": 0,
                        "data": {
                            "batch_id": "batch-001",
                            "file_urls": ["https://upload.example/paper.pdf"],
                        },
                    },
                },
                {"status_code": 200},
                {
                    "status_code": 200,
                    "json": {
                        "code": 0,
                        "data": {
                            "extract_result": [
                                {
                                    "file_name": "paper.pdf",
                                    "state": "failed",
                                    "err_code": -60018,
                                    "err_msg": "quota exhausted",
                                }
                            ]
                        },
                    },
                },
            ]
        ),
        timeout=5.0,
        poll_interval=0.0,
    )

    with pytest.raises(MinerUClientError) as error:
        client.parse_pdf(pdf_path)

    assert error.value.error_code == -60018
    assert str(error.value) == "quota exhausted"


def test_orchestrator_rotates_precise_keys_on_token_error(tmp_path) -> None:
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    pool = MinerUProviderPool(
        precise_providers=[
            MinerUProviderState(provider_key_id="key-1", token="bad", priority=1),
            MinerUProviderState(provider_key_id="key-2", token="good", priority=2),
        ]
    )
    calls: list[str] = []

    def precise_factory(token: str) -> PreciseMinerUClient:
        calls.append(token)
        if token == "bad":
            return PreciseMinerUClient(
                base_url="https://mineru.example",
                token=token,
                transport=FakeTransport(
                    [
                        {
                            "status_code": 200,
                            "json": {"code": "A0202", "msg": "bad token"},
                        }
                    ]
                ),
                timeout=5.0,
                poll_interval=0.0,
            )
        return PreciseMinerUClient(
            base_url="https://mineru.example",
            token=token,
            transport=FakeTransport(
                [
                    {
                        "status_code": 200,
                        "json": {
                            "code": 0,
                            "data": {
                                "batch_id": "batch-001",
                                "file_urls": ["https://upload.example/paper.pdf"],
                            },
                        },
                    },
                    {"status_code": 200},
                    {
                        "status_code": 200,
                        "json": {
                            "code": 0,
                            "data": {
                                "extract_result": [
                                    {
                                        "file_name": "paper.pdf",
                                        "state": "done",
                                        "full_zip_url": "https://download.example/paper.zip",
                                    }
                                ]
                            },
                        },
                    },
                    {
                        "status_code": 200,
                        "content": _build_precise_zip_bytes(),
                    },
                ]
            ),
            timeout=5.0,
            poll_interval=0.0,
        )

    result = MinerUOrchestrator(
        pool=pool,
        precise_client_factory=precise_factory,
    ).parse_pdf(pdf_path)

    assert result["markdown_body"].startswith("# Agent Paper")
    assert result["provider_key_id"] == "key-2"
    assert calls == ["bad", "good"]
    assert pool.get_provider("key-1").status.value == "disabled"


def test_lightweight_client_uses_upload_task_poll_and_markdown_download(tmp_path) -> None:
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    transport = FakeTransport(
        [
            {
                "status_code": 200,
                "json": {
                    "code": 0,
                    "data": {
                        "task_id": "task-001",
                        "file_url": "https://upload.example/paper.pdf",
                    },
                },
            },
            {"status_code": 200},
            {
                "status_code": 200,
                "json": {
                    "code": 0,
                    "data": {
                        "task_id": "task-001",
                        "state": "done",
                        "markdown_url": "https://download.example/paper.md",
                    },
                },
            },
            {
                "status_code": 200,
                "text": "# Lightweight Paper\n\n轻量解析结果。",
            },
        ]
    )
    client = LightweightMinerUClient(
        base_url="https://mineru.example",
        transport=transport,
        timeout=5.0,
        poll_interval=0.0,
    )

    result = client.parse_pdf(pdf_path)

    assert result["markdown_body"] == "# Lightweight Paper\n\n轻量解析结果。"
    assert result["metadata"]["parser"] == "mineru_lightweight"
    assert transport.calls[0]["url"] == "https://mineru.example/api/v1/agent/parse/file"
    assert transport.calls[1]["method"] == "PUT"
    assert transport.calls[1]["headers"] is None
    assert transport.calls[2]["url"] == "https://mineru.example/api/v1/agent/parse/task/task-001"
    assert transport.calls[3]["url"] == "https://download.example/paper.md"


def _build_precise_zip_bytes() -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "full.md",
            (
                "# Agent Paper\n\n工具调用需要状态管理。\n\n"
                "## Long Task Recovery\n\n恢复从已解析结果继续。"
            ),
        )
        archive.writestr(
            "content_list.json",
            """
            [
              {"type": "text", "text_level": 1, "text": "Agent Paper", "page_idx": 0},
              {"type": "text", "text": "工具调用需要状态管理。", "page_idx": 0},
              {"type": "text", "text_level": 2, "text": "Long Task Recovery", "page_idx": 1}
            ]
            """,
        )
    return buffer.getvalue()
