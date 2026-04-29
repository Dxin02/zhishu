from unittest.mock import AsyncMock, MagicMock

import pytest

from zhishu.application.chat.topic_chat import chat_on_topic
from zhishu.infrastructure.storage.file_store import FileStore


def _preview_payload() -> dict:
    return {
        "query": "attention context",
        "rewritten_query": "attention context",
        "filters": {"topic_id": "topic_ai", "tags": ["nlp"], "source_ids": []},
        "dense_hits": [],
        "sparse_hits": [],
        "reranked_hits": [
            {
                "source_id": "src_nlp",
                "chunk_id": "chunk_001",
                "score": 0.99,
                "title": "NLP Notes",
                "section_path": ["NLP"],
                "snippet": "Attention improves long-context modeling.",
                "citation_anchor": "p1#b001",
            },
            {
                "source_id": "src_ctx",
                "chunk_id": "chunk_002",
                "score": 0.88,
                "title": "Context Notes",
                "section_path": ["Transformers"],
                "snippet": "Long context quality depends on effective attention mechanisms.",
                "citation_anchor": "p2#b004",
            },
        ],
        "index": {
            "mode": "local_lexical_preview",
            "indexed_source_count": 2,
            "indexed_chunk_count": 14,
        },
    }


@pytest.mark.asyncio
async def test_chat_on_topic_uses_hits_to_build_grounded_answer(tmp_path) -> None:
    store = FileStore(tmp_path)
    agent_loop = MagicMock()
    agent_loop.process_direct = AsyncMock(return_value="Attention helps long-context modeling.")

    payload = await chat_on_topic(
        store=store,
        topic_id="topic_ai",
        query="attention context",
        agent_loop=agent_loop,
        top_k=4,
        tags=["nlp"],
        session_id="session_001",
        preview_fn=lambda **_kwargs: _preview_payload(),
    )

    assert payload["answer"] == "Attention helps long-context modeling."
    assert payload["grounded"] is True
    assert payload["citations"][0]["chunk_id"] == "chunk_001"
    assert payload["retrieval"]["used_hit_count"] == 2
    assert store.get_topic_chat_session("topic_ai", "session_001") is not None
    assert len(store.list_topic_chat_messages("topic_ai", "session_001")) == 2
    call = agent_loop.process_direct.await_args.kwargs
    assert call["session_key"] == "zhishu:topic:topic_ai:session_001"
    assert "Attention improves long-context modeling." in call["content"]


@pytest.mark.asyncio
async def test_chat_on_topic_returns_insufficient_evidence_without_model_call(tmp_path) -> None:
    store = FileStore(tmp_path)
    agent_loop = MagicMock()
    agent_loop.process_direct = AsyncMock(return_value="should not be used")

    payload = await chat_on_topic(
        store=store,
        topic_id="topic_ai",
        query="unknown question",
        agent_loop=agent_loop,
        preview_fn=lambda **_kwargs: {
            "query": "unknown question",
            "rewritten_query": "unknown question",
            "dense_hits": [],
            "sparse_hits": [],
            "reranked_hits": [],
            "index": {"mode": "local_lexical_preview"},
        },
    )

    assert payload["grounded"] is False
    assert payload["citations"] == []
    assert "不足" in payload["answer"]
    agent_loop.process_direct.assert_not_awaited()

