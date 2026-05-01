from pathlib import Path

from zhishu.core.time import utc_now
from zhishu.domain.kbs import KB
from zhishu.domain.sessions import ChatMessage, ChatSession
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
    session = ChatSession(
        session_id="session_001",
        space_id="space_ai",
        title="attention",
        summary="User is reviewing transformer notes.",
        created_at=utc_now(),
        updated_at=utc_now(),
    )

    store.save_space_chat_session(session)
    restored = store.get_space_chat_session("space_ai", "session_001")

    assert restored is not None
    assert restored.summary == "User is reviewing transformer notes."
    assert restored.session_id == "session_001"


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
