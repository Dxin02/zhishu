from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from zhishu.api.dependencies import get_agent_loop, get_file_store
from zhishu.api.routes.topic_services import router as topic_services_router
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


def _client_with_topic(tmp_path):
    store = FileStore(tmp_path)
    topic = store.create_topic(name="AI", description="", tags=[])
    store.save_source(
        Source(
            source_id="src_001",
            topic_id=topic.topic_id,
            source_type=SourceType.MARKDOWN,
            title="Transformer Notes",
            uri="memory://notes.md",
        )
    )
    store.save_chunks(
        "src_001",
        [
            Chunk(
                chunk_id="chunk_001",
                source_id="src_001",
                topic_id=topic.topic_id,
                text="Attention improves long-context modeling.",
                title="Transformer Notes",
                section_path=["NLP"],
                citation_anchor="b0001",
            )
        ],
    )
    agent_loop = MagicMock()
    agent_loop.process_direct = AsyncMock(return_value="Attention helps long context.")
    app = FastAPI()
    app.include_router(topic_services_router, prefix="/api")
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_agent_loop] = lambda: agent_loop
    return TestClient(app), store, topic


def test_topic_chat_stream_emits_sse_and_persists_assistant_message(tmp_path) -> None:
    client, store, topic = _client_with_topic(tmp_path)

    with client.stream(
        "POST",
        f"/api/topics/{topic.topic_id}/chat/stream",
        json={"query": "attention", "session_id": "session_stream"},
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: session" in body
    assert "event: retrieval" in body
    assert "event: token" in body
    assert "event: citations" in body
    assert "event: done" in body
    messages = store.list_topic_chat_messages(topic.topic_id, "session_stream")
    assert [message.role for message in messages] == ["user", "assistant"]
    assert messages[-1].content == "Attention helps long context."


def test_topic_chat_sessions_list_and_detail_restore_history(tmp_path) -> None:
    client, _store, topic = _client_with_topic(tmp_path)

    chat_response = client.post(
        f"/api/topics/{topic.topic_id}/chat",
        json={"query": "attention", "session_id": "session_restore"},
    )
    assert chat_response.status_code == 200

    sessions_response = client.get(f"/api/topics/{topic.topic_id}/chat/sessions")
    detail_response = client.get(
        f"/api/topics/{topic.topic_id}/chat/sessions/session_restore"
    )

    assert sessions_response.status_code == 200
    assert sessions_response.json()[0]["session_id"] == "session_restore"
    assert detail_response.status_code == 200
    assert [message["role"] for message in detail_response.json()["messages"]] == [
        "user",
        "assistant",
    ]
