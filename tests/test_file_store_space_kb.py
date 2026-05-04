from pathlib import Path

from zhishu.core.time import utc_now
from zhishu.domain.chunks import Chunk
from zhishu.domain.kbs import KB
from zhishu.domain.sessions import ChatMessage, ChatSession
from zhishu.domain.sources import Source, SourceType
from zhishu.domain.spaces import Space
from zhishu.infrastructure.storage.file_store import FileStore


def test_create_and_load_space_and_default_kb(tmp_path: Path):
    store = FileStore(tmp_path)
    space = Space(space_id="space_exam", name="考研")
    kb = KB(kb_id="kb_default", space_id=space.space_id, name="默认知识库", is_default=True)

    store.save_space(space)
    store.save_kb(kb)

    assert store.get_space(space.space_id).name == "考研"
    assert store.get_kb(kb.kb_id).space_id == space.space_id
    assert store.list_kbs(space_id=space.space_id)[0].is_default is True


def test_source_artifacts_live_under_kb_path(tmp_path: Path):
    store = FileStore(tmp_path)
    path = store.source_dir(space_id="space_exam", kb_id="kb_default", source_id="src_pdf")

    assert path == (
        tmp_path
        / "data"
        / "spaces"
        / "space_exam"
        / "kbs"
        / "kb_default"
        / "sources"
        / "src_pdf"
    )


def test_space_chat_session_persists_summary_and_timestamps(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    summary_updated_at = utc_now()
    last_user_message_at = utc_now()
    last_assistant_message_at = utc_now()
    session = ChatSession(
        session_id="session_001",
        space_id="space_ai",
        title="attention",
        summary="User is reviewing transformer notes.",
        summary_updated_at=summary_updated_at,
        last_user_message_at=last_user_message_at,
        last_assistant_message_at=last_assistant_message_at,
        created_at=utc_now(),
        updated_at=utc_now(),
    )

    store.save_space_chat_session(session)
    restored = store.get_space_chat_session("space_ai", "session_001")

    assert restored is not None
    assert restored.summary == "User is reviewing transformer notes."
    assert restored.session_id == "session_001"
    assert restored.summary_updated_at == summary_updated_at
    assert restored.last_user_message_at == last_user_message_at
    assert restored.last_assistant_message_at == last_assistant_message_at


def test_space_chat_tool_trace_round_trip(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    payload = {
        "trace_id": "trace_0001",
        "space_id": "space_ai",
        "session_id": "session_001",
        "tool_name": "retrieve_knowledge",
        "arguments": {"query": "attention"},
        "result_digest": {"rewritten_query": "attention"},
        "citations": [{"chunk_id": "chunk_001"}],
        "created_at": utc_now().isoformat(),
    }

    store.save_space_chat_tool_trace(
        space_id="space_ai",
        session_id="session_001",
        trace=payload,
    )

    traces = store.list_space_chat_tool_traces("space_ai", "session_001")

    assert traces == [payload]


def test_space_chat_message_metadata_round_trip(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    store.save_space_chat_message(
        space_id="space_ai",
        session_id="session_001",
        message=ChatMessage(
            role="assistant",
            content="grounded answer",
            metadata={
                "grounded": "true",
                "citation_count": "2",
                "tool_trace_ids": "trace_0001,trace_0002",
            },
        ),
    )

    messages = store.list_space_chat_messages("space_ai", "session_001")

    assert messages[0].metadata["grounded"] == "true"
    assert messages[0].metadata["tool_trace_ids"] == "trace_0001,trace_0002"


def test_chunk_round_trip_persists_kb_and_space_ids(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    source = Source(
        source_id="src_001",
        kb_id="kb_ai",
        space_id="space_lab",
        source_type=SourceType.MARKDOWN,
        title="Hybrid RAG",
        uri="memory://hybrid-rag.md",
    )
    store.save_source(source)
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="chunk_001",
                source_id="src_001",
                kb_id="kb_ai",
                space_id="space_lab",
                text="稠密向量负责语义召回。",
                title="Hybrid RAG",
                metadata={"source_type": "markdown"},
            )
        ],
    )

    chunks = store.get_chunks(source.source_id)

    assert len(chunks) == 1
    assert chunks[0].kb_id == "kb_ai"
    assert chunks[0].space_id == "space_lab"
    assert chunks[0].topic_id == "kb_ai"


def test_source_asset_round_trip_under_source_dir(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    source = Source(
        source_id="src_001",
        kb_id="kb_ai",
        space_id="space_lab",
        source_type=SourceType.PDF,
        title="Hybrid RAG",
        uri="file:///tmp/hybrid-rag.pdf",
    )
    store.save_source(source)

    store.save_source_assets(
        source_id=source.source_id,
        assets={
            "fig-1.png": {
                "content_type": "image/png",
                "data_base64": "QUJD",
            }
        },
    )

    path = store.get_source_asset_path(source.source_id, "fig-1.png")

    assert path is not None
    assert path == (
        tmp_path
        / "data"
        / "spaces"
        / "space_lab"
        / "kbs"
        / "kb_ai"
        / "sources"
        / "src_001"
        / "assets"
        / "fig-1.png"
    )
    assert path.read_bytes() == b"ABC"


def test_chunk_compat_reads_legacy_topic_only_payload(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    source_dir = store.source_dir(space_id="space_lab", kb_id="kb_ai", source_id="src_legacy")
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "source.json").write_text(
        """{
  "source_id": "src_legacy",
  "kb_id": "kb_ai",
  "space_id": "space_lab",
  "source_type": "markdown",
  "title": "Legacy",
  "uri": "memory://legacy.md",
  "status": "created",
  "tags": [],
  "metadata": {},
  "created_at": "2026-05-03T00:00:00+00:00",
  "updated_at": "2026-05-03T00:00:00+00:00"
}""",
        encoding="utf-8",
    )
    (source_dir / "chunks.jsonl").write_text(
        '{"chunk_id":"chunk_legacy","source_id":"src_legacy","topic_id":"kb_ai","text":"legacy text","title":"Legacy"}\n',
        encoding="utf-8",
    )

    chunks = store.get_chunks("src_legacy")

    assert len(chunks) == 1
    assert chunks[0].kb_id == "kb_ai"
    assert chunks[0].space_id == "space_lab"
    assert chunks[0].topic_id == "kb_ai"
