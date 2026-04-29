from zhishu.application.ingestion.chunking import build_chunks, materialize_parent_child_chunks
from zhishu.application.ingestion.markdown import normalize_markdown
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source, SourceStatus, SourceType


def test_build_chunks_groups_paragraphs_by_section() -> None:
    source = Source(
        source_id="src_md",
        topic_id="topic_001",
        source_type=SourceType.MARKDOWN,
        title="RAG Notes",
        uri="memory://rag-notes.md",
        status=SourceStatus.COMPLETED,
        tags=["rag"],
    )
    document = normalize_markdown(
        source=source,
        content=(
            "# Hybrid RAG\n\n"
            "向量检索适合语义召回。\n\n"
            "关键词检索适合精确术语。\n\n"
            "## Rerank\n\n"
            "重排用于提升最终证据质量。"
        ),
    )

    chunks = build_chunks(source=source, document=document, max_chars=200)

    assert len(chunks) == 2
    assert chunks[0].chunk_id == "chunk_src_md_001"
    assert chunks[0].section_path == ["Hybrid RAG"]
    assert chunks[0].block_ids == ["b0002", "b0003"]
    assert chunks[0].citation_anchor == "b0002"
    assert "关键词检索" in chunks[0].text
    assert chunks[1].section_path == ["Hybrid RAG", "Rerank"]
    assert chunks[1].block_ids == ["b0005"]


def test_build_chunks_splits_when_text_exceeds_budget() -> None:
    source = Source(
        source_id="src_md",
        topic_id="topic_001",
        source_type=SourceType.MARKDOWN,
        title="Long Notes",
        uri="memory://long.md",
        status=SourceStatus.COMPLETED,
    )
    document = normalize_markdown(
        source=source,
        content="# Long\n\n第一段内容较长。\n\n第二段内容也较长。",
    )

    chunks = build_chunks(source=source, document=document, max_chars=20)

    assert len(chunks) == 2
    assert chunks[0].block_ids == ["b0002"]
    assert chunks[1].block_ids == ["b0003"]


def test_build_chunks_outputs_ragflow_style_metadata_and_parent_child() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="正确认识和把握主观能动性和客观规律性的关系。",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="paragraph",
                text="正确认识和把握主观能动性和客观规律性的关系。必须尊重客观规律。",
                page_no=1,
                section_path=["34.【马原】唯物论"],
                metadata={"position_int": [[1, 10, 200, 30, 80]], "layout_type": "text"},
            )
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parent_child": {"use_parent_child": True, "children_delimiter": "。"}},
    )

    assert chunks
    assert chunks[0].metadata["chunker"] == "local-ragflow-style-naive"
    assert "主观" in chunks[0].metadata["content_ltks"]
    assert chunks[0].metadata["position_int"] == "[[1, 10, 200, 30, 80]]"
    assert chunks[0].metadata["content_with_weight"].startswith("34.【马原】唯物论")
    assert "mom_with_weight" in chunks[0].metadata
    assert chunks[0].metadata["mom_id"]
    assert "客观规律" in chunks[0].metadata["mom_with_weight"]


def test_build_chunks_book_parser_can_merge_small_neighbor_sections_for_pdf() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n第一段。\n\n第二段。\n\n# 第二章\n\n第三段。",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="第一章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 30]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="第一段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 50]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="第二段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 70]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="第二章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 71, 90]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="第三段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 91, 110]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "book"},
    )

    assert len(chunks) == 1
    assert chunks[0].metadata["chunker"] == "local-ragflow-style-book"
    assert "第一章" in chunks[0].metadata["content_with_weight"]
    assert "第二章" in chunks[0].metadata["content_with_weight"]
    assert "第三段。" in chunks[0].metadata["content_with_weight"]


def test_build_chunks_book_chunk_method_alias_uses_book_dispatch() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n第一段。\n\n# 第二章\n\n第二段。",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="第一章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 30]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="第一段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 50]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="heading",
                text="第二章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 51, 70]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text="第二段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 90]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"chunk_method": "book"},
    )

    assert len(chunks) == 1
    assert chunks[0].metadata["chunker"] == "local-ragflow-style-book"


def test_build_chunks_paper_parser_groups_preamble_with_first_section() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="paper.pdf",
        language="zh",
        markdown_body=(
            "Paper Title\n\nAbstract\n\n摘要内容。\n\n1 Introduction\n\n引言内容。"
            "\n\n2 Method\n\n方法内容。"
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="Paper Title",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 30]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="heading",
                text="Abstract",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 31, 50]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="摘要内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 70]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="1 Introduction",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 71, 90]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="引言内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 91, 110]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="heading",
                text="2 Method",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 111, 130]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="方法内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 131, 150]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "paper"},
    )

    assert len(chunks) == 2
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"local-ragflow-style-paper"}
    assert chunks[0].text == "Paper Title\nAbstract\n1 Introduction\n摘要内容。\n引言内容。"
    assert chunks[0].section_path == ["Paper Title", "Abstract", "1 Introduction"]
    assert chunks[1].text == "2 Method\n方法内容。"
    assert "Abstract" not in chunks[1].text


def test_build_chunks_paper_chunk_method_alias_uses_paper_dispatch() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="paper.pdf",
        language="zh",
        markdown_body=(
            "Paper Title\n\nAbstract\n\n摘要内容。\n\n1 Introduction\n\n引言内容。"
            "\n\n2 Method\n\n方法内容。"
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="Paper Title",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 30]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="heading",
                text="Abstract",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 31, 50]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="摘要内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 70]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="1 Introduction",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 71, 90]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="引言内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 91, 110]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="heading",
                text="2 Method",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 111, 130]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="方法内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 131, 150]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"chunk_method": "paper"},
    )

    assert len(chunks) == 2
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"local-ragflow-style-paper"}


def test_build_chunks_explicit_naive_parser_keeps_heading_rich_pdf_on_naive_path() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n第一句。第二句。\n\n# 第二章\n\n第三句。",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="第一章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 30]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="第一句。第二句。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 50]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="heading",
                text="第二章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 51, 70]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text="第三句。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 90]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={
            "parser_id": "naive",
            "parent_child": {"use_parent_child": True, "children_delimiter": "。"},
        },
    )

    assert len(chunks) == 3
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"local-ragflow-style-naive"}
    assert chunks[0].metadata["mom_id"] == chunks[1].metadata["mom_id"]
    assert chunks[0].metadata["content_with_weight"].startswith("第一章")
    assert chunks[0].metadata["mom_with_weight"].startswith("第一章")
    assert "第二章" in chunks[2].metadata["content_with_weight"]


def test_build_chunks_default_pdf_dispatch_keeps_heading_rich_pdf_on_naive_path() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n第一句。第二句。\n\n# 第二章\n\n第三句。",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="第一章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 30]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="第一句。第二句。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 50]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="heading",
                text="第二章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 51, 70]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text="第三句。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 90]]},
            ),
        ],
    )

    explicit_naive_chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={
            "parser_id": "naive",
            "parent_child": {"use_parent_child": True, "children_delimiter": "。"},
        },
    )
    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parent_child": {"use_parent_child": True, "children_delimiter": "。"}},
    )

    assert len(chunks) == 3
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"local-ragflow-style-naive"}
    assert chunks[0].metadata["mom_id"] == chunks[1].metadata["mom_id"]
    assert [chunk.text for chunk in chunks] == [chunk.text for chunk in explicit_naive_chunks]
    assert [chunk.metadata["content_with_weight"] for chunk in chunks] == [
        chunk.metadata["content_with_weight"] for chunk in explicit_naive_chunks
    ]


def test_build_chunks_pdf_emits_separate_text_and_media_chunks() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body=(
            "# 第一章\n\n正文段落。\n\n"
            "<table><tr><td>值1</td></tr></table>\n\n"
            "**Figure:** 图1 说明"
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="第一章",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 20]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="正文段落。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 21, 40]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="table",
                text="列1 值1",
                markdown="<table><tr><th>列1</th></tr><tr><td>值1</td></tr></table>",
                page_no=1,
                metadata={
                    "layout_type": "table",
                    "position_int": [[1, 10, 100, 41, 60]],
                    "table_html": "<table><tr><th>列1</th></tr><tr><td>值1</td></tr></table>",
                },
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="figure",
                text="图1 说明",
                markdown="**Figure:** 图1 说明",
                page_no=1,
                metadata={
                    "layout_type": "figure",
                    "position_int": [[1, 10, 100, 61, 80]],
                    "figure_kind": "diagram",
                },
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "naive"},
    )

    assert len(chunks) == 3

    text_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "text")
    table_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "table")
    image_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "image")

    assert text_chunk.block_ids == ["b0002"]
    assert "正文段落。" in text_chunk.text
    assert "列1 值1" not in text_chunk.text
    assert "图1 说明" not in text_chunk.text

    assert table_chunk.block_ids == ["b0003"]
    assert table_chunk.text == "列1 值1"
    assert table_chunk.metadata["doc_type_kwd"] == "table"
    assert table_chunk.metadata["table_html"].startswith("<table>")

    assert image_chunk.block_ids == ["b0004"]
    assert image_chunk.text == "图1 说明"
    assert image_chunk.metadata["doc_type_kwd"] == "image"
    assert image_chunk.metadata["figure_kind"] == "diagram"


def test_build_chunks_does_not_materialize_parent_for_unsplit_child() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="第一，坚持认识与实践的统一。",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="paragraph",
                text="第一，坚持认识与实践的统一。",
                page_no=1,
                section_path=["34.【马原】认识论"],
                metadata={"position_int": [[1, 10, 200, 30, 80]], "layout_type": "text"},
            )
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parent_child": {"use_parent_child": True, "children_delimiter": "\n"}},
    )

    assert len(chunks) == 1
    assert "mom_with_weight" not in chunks[0].metadata
    assert not chunks[0].mom_id

    materialized = materialize_parent_child_chunks(chunks)
    assert len(materialized) == 1
    assert materialized[0].available_int == 1


def test_materialize_parent_child_preserves_parent_content_with_weight() -> None:
    child = Chunk(
        chunk_id="child_001",
        source_id="src_pdf",
        topic_id="topic_001",
        text="子块内容。",
        title="real.pdf",
        section_path=["第一章"],
        block_ids=["b0001"],
        page_no=1,
        citation_anchor="p1#b0001",
        mom_id="parent_001",
        metadata={
            "source_type": "pdf",
            "chunker": "local-ragflow-style-naive",
            "content_with_weight": "第一章\n子块内容。",
            "mom_id": "parent_001",
            "mom_with_weight": "第一章\n父块内容。",
            "position_int": "[[1, 10, 100, 10, 30]]",
            "page_num_int": "[1]",
            "top_int": "[10]",
        },
    )

    materialized = materialize_parent_child_chunks([child])

    assert len(materialized) == 2
    assert materialized[0].available_int == 0
    assert materialized[0].metadata["content_with_weight"] == "第一章\n父块内容。"
