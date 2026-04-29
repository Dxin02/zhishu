from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from apps.api.main import create_app
from zhishu.api.dependencies import get_agent_loop, get_file_store
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


def test_topic_services_api_exposes_chat_memory_and_reports(tmp_path) -> None:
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
    agent_loop.process_direct = AsyncMock(
        side_effect=[
            "Attention helps long-context modeling.",
            '{"core_concepts":["attention"],"reading_progress":["read one note"]}',
            (
                '{"title":"Report","summary":"Attention is central.",'
                '"key_points":["attention"],"open_questions":[]}'
            ),
        ]
    )
    app = create_app()
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_agent_loop] = lambda: agent_loop
    client = TestClient(app)

    chat_response = client.post(
        f"/api/topics/{topic.topic_id}/chat",
        json={"query": "attention", "session_id": "session_001"},
    )
    memory_response = client.post(f"/api/topics/{topic.topic_id}/memory/refresh", json={})
    report_response = client.post(f"/api/topics/{topic.topic_id}/reports/generate", json={})

    assert chat_response.status_code == 200
    assert chat_response.json()["grounded"] is True
    assert memory_response.status_code == 200
    assert memory_response.json()["core_concepts"] == ["attention"]
    assert report_response.status_code == 200
    assert report_response.json()["title"] == "Report"
