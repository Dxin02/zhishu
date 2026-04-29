from unittest.mock import AsyncMock, MagicMock

import pytest

from zhishu.application.memory.topic_memory import get_topic_memory, refresh_topic_memory
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


@pytest.mark.asyncio
async def test_refresh_topic_memory_builds_and_persists_memory_from_chunks(tmp_path) -> None:
    store = FileStore(tmp_path)
    store.save_source(
        Source(
            source_id="src_001",
            topic_id="topic_ai",
            source_type=SourceType.MARKDOWN,
            title="Transformer Notes",
            uri="memory://notes.md",
            tags=["nlp"],
        )
    )
    store.save_chunks(
        "src_001",
        [
            Chunk(
                chunk_id="chunk_001",
                source_id="src_001",
                topic_id="topic_ai",
                block_ids=["b001"],
                text="Attention improves long-context modeling.",
                title="Transformer Notes",
                section_path=["NLP"],
                citation_anchor="p1#b001",
            )
        ],
    )
    agent_loop = MagicMock()
    agent_loop.process_direct = AsyncMock(
        return_value=(
            '{"core_concepts":["attention"],'
            '"reading_progress":["Reviewed 1 indexed source."],'
            '"open_questions":["How does attention scale?"],'
            '"stage_summaries":["Finished the first transformer reading pass."],'
            '"misconceptions":["Attention does not eliminate all context bottlenecks."],'
            '"user_preferences":["Use concise explanations."]}'
        )
    )

    memory = await refresh_topic_memory(
        store=store,
        topic_id="topic_ai",
        agent_loop=agent_loop,
        max_chunks=4,
    )

    assert memory.core_concepts == ["attention"]
    assert memory.reading_progress == ["Reviewed 1 indexed source."]
    assert memory.user_preferences == ["Use concise explanations."]
    assert store.get_topic_memory("topic_ai") == memory
    assert (
        "Attention improves long-context modeling."
        in agent_loop.process_direct.await_args.kwargs["content"]
    )


def test_get_topic_memory_returns_default_when_memory_missing(tmp_path) -> None:
    store = FileStore(tmp_path)

    memory = get_topic_memory(store=store, topic_id="topic_ai")

    assert memory.topic_id == "topic_ai"
    assert memory.core_concepts == []
