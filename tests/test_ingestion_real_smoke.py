from pathlib import Path

from zhishu.application.ingestion.pdf import ingest_pdf_file
from zhishu.application.ingestion.source_import import import_source
from zhishu.domain.jobs import IngestStage
from zhishu.domain.sources import SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "ingestion"


def test_real_markdown_fixture_preserves_sections_and_artifacts(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="真实 Markdown 审计", description="", tags=[])
    markdown_text = (FIXTURES_DIR / "real_notes.md").read_text(encoding="utf-8")

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.MARKDOWN,
        title="知枢 README 片段",
        content=markdown_text,
        tags=["real", "markdown"],
    )

    assert source.status == SourceStatus.COMPLETED
    assert job.stage == IngestStage.CHUNKED
    assert _read_document_markdown(store, source.source_id).startswith("# 知枢")

    blocks = store.get_blocks(source.source_id)
    assert len(blocks) >= 6
    assert blocks[0].block_type == "heading"
    assert blocks[1].section_path == ["知枢"]
    assert any(block.section_path == ["知枢", "第一版目标"] for block in blocks)

    _assert_chunk_traceability(store=store, source_id=source.source_id)


def test_real_web_snapshot_builds_readable_blocks_with_metadata(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="真实网页审计", description="", tags=[])
    html_text = (FIXTURES_DIR / "pep8_snapshot.html").read_text(encoding="utf-8")

    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.WEB,
        title="PEP 8 Snapshot",
        uri="https://peps.python.org/pep-0008/",
        content=html_text,
        tags=["real", "web"],
    )

    assert source.status == SourceStatus.COMPLETED
    assert job.stage == IngestStage.CHUNKED
    assert source.metadata["parser"] == "readability"
    assert source.metadata["site_name"] == "peps.python.org"

    markdown_body = _read_document_markdown(store, source.source_id)
    blocks = store.get_blocks(source.source_id)
    assert "PEP 8" in markdown_body
    assert any(block.block_type == "heading" for block in blocks)
    assert any(block.block_type == "paragraph" for block in blocks)
    assert len(blocks) >= 5

    _assert_chunk_traceability(store=store, source_id=source.source_id)


def test_real_pdf_fixture_keeps_page_numbers_and_chunk_citations(tmp_path) -> None:
    store = FileStore(tmp_path)
    pdf_path = FIXTURES_DIR / "real_dummy.pdf"

    source, document, job = ingest_pdf_file(
        store=store,
        path=pdf_path,
        source_id="src_real_pdf",
        topic_id="topic_real_pdf",
        parser=lambda path: {
            "title": "Dummy PDF file",
            "markdown_body": "# Dummy PDF file\n\nDummy PDF file",
            "blocks": [
                {
                    "block_id": "b0001",
                    "block_type": "heading",
                    "text": "Dummy PDF file",
                    "markdown": "# Dummy PDF file",
                    "page_no": 1,
                    "section_path": ["Dummy PDF file"],
                },
                {
                    "block_id": "b0002",
                    "block_type": "paragraph",
                    "text": "Dummy PDF file",
                    "markdown": "Dummy PDF file",
                    "page_no": 1,
                    "section_path": ["Dummy PDF file"],
                },
            ],
            "metadata": {"parser": "fixture_mineru_precise"},
        },
    )

    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 10_000
    assert source.source_type == SourceType.PDF
    assert source.status == SourceStatus.CHUNKED
    assert job.stage == IngestStage.CHUNKED
    assert document.blocks[1].page_no == 1
    assert source.metadata["parser"] == "fixture_mineru_precise"

    _assert_chunk_traceability(store=store, source_id=source.source_id, expect_page_anchor=True)


def _read_document_markdown(store: FileStore, source_id: str) -> str:
    return (store.sources_dir / source_id / "document.md").read_text(encoding="utf-8")


def _assert_chunk_traceability(
    *,
    store: FileStore,
    source_id: str,
    expect_page_anchor: bool = False,
) -> None:
    blocks = store.get_blocks(source_id)
    chunks = store.get_chunks(source_id)

    assert blocks, "blocks.jsonl 不应为空"
    assert chunks, "chunks.jsonl 不应为空"

    block_index = {block.block_id: block for block in blocks}
    for chunk in chunks:
        assert chunk.chunk_id
        assert chunk.source_id == source_id
        assert chunk.topic_id
        assert chunk.block_ids
        assert chunk.text.strip()
        assert chunk.citation_anchor
        for block_id in chunk.block_ids:
            assert block_id in block_index

        first_block_id = chunk.block_ids[0]
        if expect_page_anchor:
            assert chunk.citation_anchor.endswith(f"#{first_block_id}")
            assert chunk.citation_anchor.startswith("p")
        else:
            assert chunk.citation_anchor == first_block_id or chunk.citation_anchor.endswith(
                f"#{first_block_id}"
            )
