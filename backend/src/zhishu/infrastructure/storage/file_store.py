from __future__ import annotations

import json
import shutil
import base64
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from zhishu.core.ids import new_id
from zhishu.core.time import utc_now
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.jobs import IngestJob, IngestJobAttempt, IngestParseMode, IngestStage
from zhishu.domain.kbs import KB
from zhishu.domain.sessions import ChatMessage, ChatSession
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.domain.spaces import Space

_T = TypeVar("_T")


class FileStore:
    """第一阶段使用的文件存储。

    这里先不急着引入数据库，原因有两个：
    1. 知枢后续需要大量保留中间产物，文件系统天然适合调试和人工检查。
    2. 第一阶段的目标是先把 topic/source 的“真相源”立住，再逐步往上接摄入、检索和 AgentLoop。
    """

    def __init__(self, workspace: Path | str) -> None:
        self.workspace = Path(workspace)
        # 新项目统一把应用内部状态收敛到 workspace/data 下，避免早期文件散落。
        self.data_dir = self.workspace / "data"
        self.spaces_dir = self.data_dir / "spaces"
        self.sources_dir = self.data_dir / "sources"
        self.jobs_dir = self.data_dir / "jobs"
        self.spaces_dir.mkdir(parents=True, exist_ok=True)
        self.sources_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)

    def create_space(
        self,
        *,
        name: str,
        description: str = "",
    ) -> Space:
        space = Space(space_id=new_id("space"), name=name, description=description)
        self.save_space(space)
        return space

    def save_space(self, space: Space) -> None:
        space_dir = self.spaces_dir / space.space_id
        space_dir.mkdir(parents=True, exist_ok=True)
        _write_json(space_dir / "space.json", _to_jsonable(space))

    def get_space(self, space_id: str) -> Space | None:
        path = self.spaces_dir / space_id / "space.json"
        if not path.exists():
            return None
        return _space_from_dict(_read_json(path))

    def list_spaces(self) -> list[Space]:
        spaces: list[Space] = []
        for path in sorted(self.spaces_dir.glob("*/space.json")):
            spaces.append(_space_from_dict(_read_json(path)))
        return spaces

    def delete_space(self, space_id: str) -> bool:
        space_dir = self.spaces_dir / space_id
        if not space_dir.exists():
            return False
        kb_ids = [kb.kb_id for kb in self.list_kbs(space_id=space_id)]
        shutil.rmtree(space_dir)
        for kb_id in kb_ids:
            uploads_dir = self.data_dir / "uploads" / kb_id
            if uploads_dir.exists():
                shutil.rmtree(uploads_dir)
        for job_path in sorted(self.jobs_dir.glob("*.json")):
            payload = _read_json(job_path)
            if payload.get("space_id") == space_id:
                job_path.unlink()
        return True

    def update_space(
        self,
        *,
        space_id: str,
        name: str | None = None,
        description: str | None = None,
    ) -> Space | None:
        space = self.get_space(space_id)
        if space is None:
            return None
        if name is not None:
            space.name = name
        if description is not None:
            space.description = description
        space.updated_at = utc_now()
        self.save_space(space)
        return space

    def save_kb(self, kb: KB) -> None:
        kb_dir = self._kb_dir(space_id=kb.space_id, kb_id=kb.kb_id)
        kb_dir.mkdir(parents=True, exist_ok=True)
        _write_json(kb_dir / "kb.json", _to_jsonable(kb))

    def create_default_kb(self, *, space_id: str) -> KB:
        kb = KB(
            kb_id=new_id("kb"),
            space_id=space_id,
            name="默认知识库",
            is_default=True,
        )
        self.save_kb(kb)
        return kb

    def get_kb(self, kb_id: str, *, space_id: str | None = None) -> KB | None:
        if space_id:
            path = self._kb_dir(space_id=space_id, kb_id=kb_id) / "kb.json"
            if not path.exists():
                return None
            return _kb_from_dict(_read_json(path))
        for path in sorted(self.spaces_dir.glob(f"*/kbs/{kb_id}/kb.json")):
            return _kb_from_dict(_read_json(path))
        return None

    def get_default_kb(self, space_id: str) -> KB | None:
        for kb in self.list_kbs(space_id=space_id):
            if kb.is_default:
                return kb
        return None

    def list_kbs(self, *, space_id: str) -> list[KB]:
        kbs: list[KB] = []
        for path in sorted((self.spaces_dir / space_id / "kbs").glob("*/kb.json")):
            kbs.append(_kb_from_dict(_read_json(path)))
        return kbs

    def source_dir(self, *, space_id: str, kb_id: str, source_id: str) -> Path:
        return self._kb_dir(space_id=space_id, kb_id=kb_id) / "sources" / source_id

    def _kb_dir(self, *, space_id: str, kb_id: str) -> Path:
        return self.spaces_dir / space_id / "kbs" / kb_id

    def _source_dir_for(self, source: Source) -> Path:
        if source.space_id and source.kb_id:
            return self.source_dir(
                space_id=source.space_id,
                kb_id=source.kb_id,
                source_id=source.source_id,
            )
        return self.sources_dir / source.source_id

    def _all_source_json_paths(self) -> list[Path]:
        return sorted(
            [
                *self.sources_dir.glob("*/source.json"),
                *self.spaces_dir.glob("*/kbs/*/sources/*/source.json"),
            ]
        )

    def _source_json_paths(self, source_id: str) -> list[Path]:
        return [
            self.sources_dir / source_id / "source.json",
            *sorted(self.spaces_dir.glob(f"*/kbs/*/sources/{source_id}/source.json")),
        ]

    def _artifact_path(self, source_id: str, filename: str) -> Path | None:
        for path in self._source_json_paths(source_id):
            if path.exists():
                return path.parent / filename
        legacy = self.sources_dir / source_id / filename
        if legacy.exists():
            return legacy
        return None

    def save_source(self, source: Source) -> None:
        source_dir = self._source_dir_for(source)
        source_dir.mkdir(parents=True, exist_ok=True)
        _write_json(source_dir / "source.json", _to_jsonable(source))

    def get_source(self, source_id: str) -> Source | None:
        for path in self._source_json_paths(source_id):
            if path.exists():
                return _source_from_dict(_read_json(path))
        return None

    def list_sources(
        self,
        *,
        space_id: str | None = None,
        kb_id: str | None = None,
    ) -> list[Source]:
        sources: list[Source] = []
        for path in self._all_source_json_paths():
            source = _source_from_dict(_read_json(path))
            if space_id is not None and source.space_id != space_id:
                continue
            if kb_id is not None and source.kb_id != kb_id:
                continue
            sources.append(source)
        return sources

    def delete_source(self, source_id: str) -> bool:
        deleted = False
        for path in self._source_json_paths(source_id):
            if path.exists():
                shutil.rmtree(path.parent)
                deleted = True
        for job_path in sorted(self.jobs_dir.glob("*.json")):
            payload = _read_json(job_path)
            if payload.get("source_id") == source_id:
                job_path.unlink()
        return deleted

    def update_source(
        self,
        *,
        source_id: str,
        title: str | None = None,
    ) -> Source | None:
        source = self.get_source(source_id)
        if source is None:
            return None
        if title is not None:
            source.title = title
        source.updated_at = utc_now()
        self.save_source(source)
        return source

    def write_document_artifacts(
        self,
        *,
        source_id: str,
        document: NormalizedDocument,
    ) -> None:
        """写入统一文档中间产物。

        `document.md` 给人看，`blocks.jsonl` 给 chunk/citation/调试使用。
        后续 PDF 和网页解析也必须写成同样的结构，避免下游出现三套处理逻辑。
        """

        source = self.get_source(source_id)
        source_dir = self._source_dir_for(source) if source is not None else self.sources_dir / source_id
        source_dir.mkdir(parents=True, exist_ok=True)
        (source_dir / "document.md").write_text(document.markdown_body, encoding="utf-8")
        with (source_dir / "blocks.jsonl").open("w", encoding="utf-8") as handle:
            for block in document.blocks:
                handle.write(json.dumps(_to_jsonable(block), ensure_ascii=False) + "\n")

    def save_source_assets(
        self,
        *,
        source_id: str,
        assets: dict[str, dict[str, str]],
    ) -> None:
        if not assets:
            return
        source = self.get_source(source_id)
        source_dir = self._source_dir_for(source) if source is not None else self.sources_dir / source_id
        assets_dir = source_dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        for asset_ref, payload in assets.items():
            if not asset_ref.strip():
                continue
            data_base64 = str(payload.get("data_base64", "") or "").strip()
            if not data_base64:
                continue
            try:
                asset_bytes = base64.b64decode(data_base64)
            except Exception:
                continue
            (assets_dir / Path(asset_ref).name).write_bytes(asset_bytes)

    def get_source_asset_path(self, source_id: str, asset_ref: str) -> Path | None:
        safe_name = Path(asset_ref).name
        if not safe_name or safe_name != asset_ref:
            return None
        artifact_root = self._artifact_path(source_id, "source.json")
        if artifact_root is None:
            return None
        path = artifact_root.parent / "assets" / safe_name
        if not path.exists() or not path.is_file():
            return None
        return path

    def get_blocks(self, source_id: str) -> list[DocumentBlock]:
        path = self._artifact_path(source_id, "blocks.jsonl")
        if path is None or not path.exists():
            return []
        return [
            _block_from_dict(json.loads(line))
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def save_chunks(self, source_id: str, chunks: list[Chunk]) -> None:
        source = self.get_source(source_id)
        source_dir = self._source_dir_for(source) if source is not None else self.sources_dir / source_id
        source_dir.mkdir(parents=True, exist_ok=True)
        with (source_dir / "chunks.jsonl").open("w", encoding="utf-8") as handle:
            for chunk in chunks:
                handle.write(json.dumps(_to_jsonable(chunk), ensure_ascii=False) + "\n")

    def get_chunks(self, source_id: str) -> list[Chunk]:
        path = self._artifact_path(source_id, "chunks.jsonl")
        if path is None or not path.exists():
            return []
        source = self.get_source(source_id)
        return [
            _chunk_from_dict(json.loads(line), source=source)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def save_job(self, job: IngestJob) -> None:
        # Job 单独落在 data/jobs 下，避免 source.json 被任务运行态频繁污染。
        _write_json(self.jobs_dir / f"{job.job_id}.json", _to_jsonable(job))

    def get_job(self, job_id: str) -> IngestJob | None:
        path = self.jobs_dir / f"{job_id}.json"
        if not path.exists():
            return None
        return _job_from_dict(_read_json(path))

    def list_jobs(
        self,
        *,
        space_id: str | None = None,
        kb_id: str | None = None,
        source_id: str | None = None,
    ) -> list[IngestJob]:
        jobs: list[IngestJob] = []
        for path in sorted(self.jobs_dir.glob("*.json")):
            job = _job_from_dict(_read_json(path))
            if space_id is not None and job.space_id != space_id:
                continue
            if kb_id is not None and job.kb_id != kb_id:
                continue
            if source_id is not None and job.source_id != source_id:
                continue
            jobs.append(job)
        return jobs

    def save_space_chat_session(self, session: ChatSession) -> None:
        path = self._space_chat_session_dir(session.space_id, session.session_id) / "session.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_json(path, _to_jsonable(session))

    def get_space_chat_session(self, space_id: str, session_id: str) -> ChatSession | None:
        path = self._space_chat_session_dir(space_id, session_id) / "session.json"
        if not path.exists():
            return None
        return _chat_session_from_dict(_read_json(path))

    def save_space_chat_message(
        self,
        *,
        space_id: str,
        session_id: str,
        message: ChatMessage,
    ) -> None:
        messages_dir = self._space_chat_session_dir(space_id, session_id) / "messages"
        messages_dir.mkdir(parents=True, exist_ok=True)
        message_id = f"msg_{len(list(messages_dir.glob('*.json'))) + 1:04d}"
        _write_json(messages_dir / f"{message_id}.json", _to_jsonable(message))

    def list_space_chat_messages(self, space_id: str, session_id: str) -> list[ChatMessage]:
        messages_dir = self._space_chat_session_dir(space_id, session_id) / "messages"
        if not messages_dir.exists():
            return []
        return [
            _chat_message_from_dict(_read_json(path))
            for path in sorted(messages_dir.glob("*.json"))
        ]

    def save_space_chat_tool_trace(
        self,
        *,
        space_id: str,
        session_id: str,
        trace: dict[str, Any],
    ) -> None:
        traces_dir = self._space_chat_session_dir(space_id, session_id) / "tool_traces"
        traces_dir.mkdir(parents=True, exist_ok=True)
        trace_id = str(trace["trace_id"])
        _write_json(traces_dir / f"{trace_id}.json", trace)

    def list_space_chat_tool_traces(self, space_id: str, session_id: str) -> list[dict[str, Any]]:
        traces_dir = self._space_chat_session_dir(space_id, session_id) / "tool_traces"
        if not traces_dir.exists():
            return []
        return [_read_json(path) for path in sorted(traces_dir.glob("*.json"))]

    def delete_space_chat_session(self, space_id: str, session_id: str) -> bool:
        session_dir = self._space_chat_session_dir(space_id, session_id)
        if not session_dir.exists():
            return False
        shutil.rmtree(session_dir)
        return True

    def update_space_chat_session(
        self,
        *,
        space_id: str,
        session_id: str,
        title: str | None = None,
    ) -> ChatSession | None:
        session = self.get_space_chat_session(space_id, session_id)
        if session is None:
            return None
        if title is not None:
            session.title = title
        session.updated_at = utc_now()
        self.save_space_chat_session(session)
        return session

    def _space_chat_session_dir(self, space_id: str, session_id: str) -> Path:
        return self.spaces_dir / space_id / "chat" / session_id


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _to_jsonable(value: Any) -> Any:
    # 领域层仍然保持 dataclass，避免过早把 Pydantic 或 ORM 污染到核心模型。
    # 因此这里显式处理 datetime / enum / list / dict，把领域对象安全落盘成 JSON。
    if is_dataclass(value):
        return {key: _to_jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, SourceType | SourceStatus):
        return value.value
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_jsonable(item) for key, item in value.items()}
    return value


def _parse_datetime(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def _space_from_dict(data: dict[str, Any]) -> Space:
    return Space(
        space_id=data["space_id"],
        name=data["name"],
        description=data.get("description", ""),
        created_at=_parse_datetime(data["created_at"]),
        updated_at=_parse_datetime(data["updated_at"]),
    )


def _kb_from_dict(data: dict[str, Any]) -> KB:
    return KB(
        kb_id=data["kb_id"],
        space_id=data["space_id"],
        name=data["name"],
        description=data.get("description", ""),
        is_default=bool(data.get("is_default", False)),
        created_at=_parse_datetime(data["created_at"]),
        updated_at=_parse_datetime(data["updated_at"]),
    )


def _source_from_dict(data: dict[str, Any]) -> Source:
    return Source(
        source_id=data["source_id"],
        kb_id=data.get("kb_id", ""),
        space_id=data.get("space_id", data.get("topic_id", "")),
        source_type=SourceType(data["source_type"]),
        title=data["title"],
        uri=data["uri"],
        status=SourceStatus(data.get("status", SourceStatus.CREATED)),
        tags=list(data.get("tags", [])),
        metadata=dict(data.get("metadata", {})),
        created_at=_parse_datetime(data["created_at"]),
        updated_at=_parse_datetime(data["updated_at"]),
    )


def _block_from_dict(data: dict[str, Any]) -> DocumentBlock:
    return DocumentBlock(
        block_id=data["block_id"],
        block_type=data["block_type"],
        text=data["text"],
        markdown=data.get("markdown", ""),
        page_no=data.get("page_no"),
        section_path=list(data.get("section_path", [])),
        asset_refs=list(data.get("asset_refs", [])),
        metadata=dict(data.get("metadata", {})),
    )


def _chunk_from_dict(data: dict[str, Any], *, source: Source | None = None) -> Chunk:
    kb_id = str(data.get("kb_id") or data.get("topic_id") or (source.kb_id if source else ""))
    space_id = str(data.get("space_id") or (source.space_id if source else ""))
    return Chunk(
        chunk_id=data["chunk_id"],
        source_id=data["source_id"],
        kb_id=kb_id,
        space_id=space_id,
        topic_id=str(data.get("topic_id") or kb_id),
        text=data["text"],
        title=data["title"],
        section_path=list(data.get("section_path", [])),
        block_ids=list(data.get("block_ids", [])),
        page_no=data.get("page_no"),
        tags=list(data.get("tags", [])),
        citation_anchor=data.get("citation_anchor", ""),
        available_int=int(data.get("available_int", 1)),
        mom_id=str(data.get("mom_id", "") or ""),
        metadata=dict(data.get("metadata", {})),
    )


def _job_from_dict(data: dict[str, Any]) -> IngestJob:
    attempts = [
        IngestJobAttempt(
            provider_key_id=item["provider_key_id"],
            parse_mode=IngestParseMode(item["parse_mode"]),
            outcome=item["outcome"],
            error_code=item.get("error_code"),
            error_message=item.get("error_message"),
        )
        for item in data.get("provider_attempts", [])
    ]
    return IngestJob(
        job_id=data["job_id"],
        source_id=data["source_id"],
        kb_id=data.get("kb_id", ""),
        space_id=data.get("space_id", data.get("topic_id", "")),
        stage=IngestStage(data["stage"]),
        last_error=data.get("last_error"),
        requested_parse_mode=IngestParseMode(
            data.get("requested_parse_mode", IngestParseMode.PRECISE_PREFERRED)
        ),
        actual_parse_mode=(
            IngestParseMode(data["actual_parse_mode"])
            if data.get("actual_parse_mode")
            else None
        ),
        selected_provider_key_id=data.get("selected_provider_key_id"),
        provider_attempts=attempts,
        fallback_required=bool(data.get("fallback_required", False)),
        fallback_reason=data.get("fallback_reason"),
        quota_snapshot=dict(data.get("quota_snapshot", {})),
    )


def _chat_session_from_dict(data: dict[str, Any]) -> ChatSession:
    return ChatSession(
        session_id=data["session_id"],
        space_id=data.get("space_id", data.get("topic_id", "")),
        title=data.get("title", ""),
        messages=[],
        summary=data.get("summary", ""),
        summary_updated_at=(
            _parse_datetime(data["summary_updated_at"])
            if data.get("summary_updated_at")
            else None
        ),
        last_user_message_at=(
            _parse_datetime(data["last_user_message_at"])
            if data.get("last_user_message_at")
            else None
        ),
        last_assistant_message_at=(
            _parse_datetime(data["last_assistant_message_at"])
            if data.get("last_assistant_message_at")
            else None
        ),
        created_at=_parse_datetime(data["created_at"]),
        updated_at=_parse_datetime(data["updated_at"]),
    )


def _chat_message_from_dict(data: dict[str, Any]) -> ChatMessage:
    return ChatMessage(
        role=data["role"],
        content=data["content"],
        created_at=_parse_datetime(data["created_at"]),
        metadata=dict(data.get("metadata", {})),
    )
