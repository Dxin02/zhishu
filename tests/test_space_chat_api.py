from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from apps.api.main import create_app
from zhishu.api.dependencies import get_agent_loop, get_file_store
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.vectorstore.milvus import MilvusConfigurationError
from zhishu.infrastructure.storage.file_store import FileStore


def _build_space_chat_client(tmp_path):
    store = FileStore(tmp_path)
    space = store.create_space(name="AI", description="")
    kb = store.create_default_kb(space_id=space.space_id)
    source = Source(
        source_id="src_001",
        space_id=space.space_id,
        kb_id=kb.kb_id,
        source_type=SourceType.MARKDOWN,
        title="Transformer Notes",
        uri="memory://notes.md",
        status=SourceStatus.READY,
        tags=["nlp"],
    )
    store.save_source(source)
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="chunk_001",
                source_id=source.source_id,
                topic_id=kb.kb_id,
                text="Attention improves long-context modeling.",
                title=source.title,
                section_path=["NLP"],
                citation_anchor="b0001",
                tags=["nlp"],
                metadata={"source_type": "markdown"},
            )
        ],
    )
    agent_loop = MagicMock()
    agent_loop.run_space_turn = AsyncMock(
        return_value=MagicMock(
            answer="Attention helps long-context modeling.",
            grounded=True,
            rewritten_query="attention",
            citations=[
                {
                    "source_id": source.source_id,
                    "chunk_id": "chunk_001",
                    "title": source.title,
                    "section_path": ["NLP"],
                    "citation_anchor": "b0001",
                    "snippet": "Attention improves long-context modeling.",
                    "score": 0.9,
                }
            ],
            retrieval={
                "mode": "lexical",
                "indexed_source_count": 1,
                "indexed_chunk_count": 1,
                "dense_hit_count": 0,
                "sparse_hit_count": 1,
                "reranked_hit_count": 1,
                "used_hit_count": 1,
            },
            tool_traces=[
                {
                    "trace_id": "trace_0001",
                    "space_id": space.space_id,
                    "session_id": "session_001",
                    "tool_name": "retrieve_knowledge",
                    "arguments": {"query": "attention"},
                    "result_digest": {"rewritten_query": "attention"},
                    "citations": [{"chunk_id": "chunk_001"}],
                    "created_at": "2026-05-01T00:00:00+00:00",
                }
            ],
            summary="User is reviewing transformer notes.",
        )
    )
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_agent_loop] = lambda: agent_loop
    client = TestClient(app)
    return client, store, space, kb, agent_loop


def test_space_chat_returns_grounded_answer_and_persists_history(tmp_path) -> None:
    client, store, space, kb, agent_loop = _build_space_chat_client(tmp_path)

    response = client.post(
        f"/api/spaces/{space.space_id}/chat",
        json={"query": "attention", "session_id": "session_001", "kb_ids": [kb.kb_id]},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["space_id"] == space.space_id
    assert payload["session_id"] == "session_001"
    assert payload["grounded"] is True
    assert payload["citations"][0]["chunk_id"] == "chunk_001"
    assert payload["answer"] == "Attention helps long-context modeling."
    assert payload["tool_traces"][0]["tool_name"] == "retrieve_knowledge"
    agent_loop.run_space_turn.assert_awaited_once()
    assert agent_loop.run_space_turn.await_args.kwargs["retrieval_mode"] == "milvus"
    messages = store.list_space_chat_messages(space.space_id, "session_001")
    assert [message.role for message in messages] == ["user", "assistant"]
    assert messages[-1].metadata["tool_trace_ids"] == "trace_0001"
    traces = store.list_space_chat_tool_traces(space.space_id, "session_001")
    assert traces[0]["tool_name"] == "retrieve_knowledge"
    session = store.get_space_chat_session(space.space_id, "session_001")
    assert session is not None
    assert session.summary == "User is reviewing transformer notes."


def test_space_chat_sessions_list_and_detail_restore_history(tmp_path) -> None:
    client, _store, space, kb, _agent_loop = _build_space_chat_client(tmp_path)

    chat_response = client.post(
        f"/api/spaces/{space.space_id}/chat",
        json={"query": "attention", "session_id": "session_restore", "kb_ids": [kb.kb_id]},
    )
    assert chat_response.status_code == 200

    sessions_response = client.get(f"/api/spaces/{space.space_id}/chat/sessions")
    detail_response = client.get(
        f"/api/spaces/{space.space_id}/chat/sessions/session_restore"
    )

    assert sessions_response.status_code == 200
    assert sessions_response.json()[0]["session_id"] == "session_restore"
    assert detail_response.status_code == 200
    assert [message["role"] for message in detail_response.json()["messages"]] == [
        "user",
        "assistant",
    ]


def test_space_chat_can_override_retrieval_mode(tmp_path) -> None:
    client, _store, space, kb, agent_loop = _build_space_chat_client(tmp_path)

    response = client.post(
        f"/api/spaces/{space.space_id}/chat",
        json={
            "query": "attention",
            "session_id": "session_auto",
            "kb_ids": [kb.kb_id],
            "retrieval_mode": "auto",
        },
    )

    assert response.status_code == 200
    assert agent_loop.run_space_turn.await_args.kwargs["retrieval_mode"] == "auto"


def test_space_chat_surfaces_milvus_configuration_errors(tmp_path) -> None:
    client, _store, space, kb, agent_loop = _build_space_chat_client(tmp_path)
    agent_loop.run_space_turn.side_effect = MilvusConfigurationError("Milvus is unavailable")

    response = client.post(
        f"/api/spaces/{space.space_id}/chat",
        json={"query": "attention", "session_id": "session_fail", "kb_ids": [kb.kb_id]},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Milvus is unavailable"
