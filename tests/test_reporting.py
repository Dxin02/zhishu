from unittest.mock import AsyncMock, MagicMock

import pytest

from zhishu.application.reports.reporting import generate_stage_report, list_stage_reports
from zhishu.domain.chunks import Chunk
from zhishu.domain.memory import TopicMemory
from zhishu.domain.reports import StageReport
from zhishu.domain.sources import Source, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


@pytest.mark.asyncio
async def test_generate_stage_report_builds_and_persists_report(tmp_path) -> None:
    store = FileStore(tmp_path)
    store.save_topic_memory(
        TopicMemory(
            topic_id="topic_ai",
            core_concepts=["attention"],
            reading_progress=["Reviewed 2 sources"],
            open_questions=["How does attention scale?"],
            stage_summaries=["Finished the first transformer reading pass."],
            misconceptions=[],
        )
    )
    store.save_source(
        Source(
            source_id="src_001",
            topic_id="topic_ai",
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
                topic_id="topic_ai",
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
            '{"title":"Transformer Reading Report",'
            '"summary":"The current batch centers on attention.",'
            '"key_points":["Attention is the main concept."],'
            '"open_questions":["How does attention scale with longer context?"]}'
        )
    )

    report = await generate_stage_report(
        store=store,
        topic_id="topic_ai",
        agent_loop=agent_loop,
        source_ids=["src_001"],
    )

    assert report.title == "Transformer Reading Report"
    assert report.source_ids == ["src_001"]
    assert report.citations[0]["chunk_id"] == "chunk_001"
    assert list_stage_reports(store=store, topic_id="topic_ai")[0] == report
    assert "Reviewed 2 sources" in agent_loop.process_direct.await_args.kwargs["content"]


def test_list_stage_reports_returns_latest_first(tmp_path) -> None:
    store = FileStore(tmp_path)
    store.append_stage_report(
        StageReport(
            report_id="report_old",
            topic_id="topic_ai",
            title="Old",
            summary="Old summary",
            generated_at="2026-04-21T10:00:00+00:00",
        )
    )
    store.append_stage_report(
        StageReport(
            report_id="report_new",
            topic_id="topic_ai",
            title="New",
            summary="New summary",
            generated_at="2026-04-21T12:00:00+00:00",
        )
    )

    reports = list_stage_reports(store=store, topic_id="topic_ai")

    assert [report.report_id for report in reports] == ["report_new", "report_old"]

