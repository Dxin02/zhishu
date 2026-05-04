import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from zhishu.api.main import create_app
from zhishu.api.dependencies import get_agent_loop, get_file_store
from zhishu.api.routes.chat import _stream_answer, direct_chat, direct_chat_stream
from zhishu.api.schemas import DirectChatRequest
from zhishu.application.chat.space_chat import chat_in_space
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
    assert json.loads(messages[-1].metadata["citations"])[0]["chunk_id"] == "chunk_001"
    traces = store.list_space_chat_tool_traces(space.space_id, "session_001")
    assert traces[0]["tool_name"] == "retrieve_knowledge"
    session = store.get_space_chat_session(space.space_id, "session_001")
    assert session is not None
    assert session.summary == "User is reviewing transformer notes."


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


def test_direct_chat_returns_answer_without_space(tmp_path) -> None:
    calls = []

    class _DirectAgentLoop:
        async def process_direct(self, **kwargs):
            calls.append(kwargs)
            return "直接对话回答。"

    agent_loop = _DirectAgentLoop()
    payload = DirectChatRequest(
        query="你好",
        history=[
            {
                "role": "user",
                "content": "之前的问题",
            }
        ],
    )

    response = asyncio.run(
        direct_chat(
            payload,
            agent_loop=agent_loop,
        )
    )

    assert response["answer"] == "直接对话回答。"
    assert calls == [
        {
            "content": "你好",
            "history": [{"role": "user", "content": "之前的问题"}],
            "session_key": "direct",
            "channel": "web",
            "chat_id": "direct",
        }
    ]


def test_direct_chat_stream_returns_sse_events() -> None:
    class _DirectAgentLoop:
        async def process_direct(self, **_kwargs):
            return "流式回答"

    response = asyncio.run(
        direct_chat_stream(
            DirectChatRequest(
                query="你好",
            ),
            agent_loop=_DirectAgentLoop(),
        )
    )

    assert isinstance(response, StreamingResponse)
    assert response.media_type == "text/event-stream"
    body = "".join(_stream_answer("流式回答"))
    assert 'data: {"type":"content","content":"流"}' in body
    assert 'data: {"type":"done"}' in body


def test_chat_in_space_persists_citations_for_session_restore(tmp_path) -> None:
    _client, store, space, kb, agent_loop = _build_space_chat_client(tmp_path)

    result = asyncio.run(
        chat_in_space(
            store=store,
            space_id=space.space_id,
            query="attention",
            agent_loop=agent_loop,
            kb_ids=[kb.kb_id],
            session_id="session_restore",
        )
    )

    assert result["citations"][0]["chunk_id"] == "chunk_001"
    messages = store.list_space_chat_messages(space.space_id, "session_restore")
    assistant = messages[-1]
    assert assistant.role == "assistant"
    assert json.loads(assistant.metadata["citations"])[0]["chunk_id"] == "chunk_001"


def test_delete_workspace_chat_session_route(tmp_path) -> None:
    client, store, space, kb, agent_loop = _build_space_chat_client(tmp_path)

    result = asyncio.run(
        chat_in_space(
            store=store,
            space_id=space.space_id,
            query="attention",
            agent_loop=agent_loop,
            kb_ids=[kb.kb_id],
            session_id="session_delete",
        )
    )
    assert result["session_id"] == "session_delete"
    assert store.get_space_chat_session(space.space_id, "session_delete") is not None

    response = client.delete(f"/api/workspaces/{space.space_id}/chat/sessions/session_delete")

    assert response.status_code == 204
    assert store.get_space_chat_session(space.space_id, "session_delete") is None


def test_workspace_chat_stream_returns_content_and_done_events(tmp_path) -> None:
    client, _store, space, _kb, _agent_loop = _build_space_chat_client(tmp_path)

    with client.stream(
        "POST",
        f"/api/workspaces/{space.space_id}/chat/stream",
        json={"query": "attention"},
    ) as response:
        assert response.status_code == 200
        body = "\n".join(response.iter_lines())

    assert 'data: {"type":"content","content":"A"}' in body
    assert 'data: {"type":"meta"' in body
    assert 'data: {"type":"done"}' in body
