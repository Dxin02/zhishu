from zhishu.application.ingestion.chunking import build_chunks, materialize_parent_child_chunks
from zhishu.application.ingestion.markdown import normalize_markdown
from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source, SourceStatus, SourceType


def test_build_chunks_groups_paragraphs_by_section() -> None:
    source = Source(
        source_id="src_md",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.MARKDOWN,
        title="RAG Notes",
        uri="memory://rag-notes.md",
        status=SourceStatus.READY,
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
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.MARKDOWN,
        title="Long Notes",
        uri="memory://long.md",
        status=SourceStatus.READY,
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
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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
    assert chunks[0].metadata["chunker"] == "zhishu-pdf-naive"
    assert "主观" in chunks[0].metadata["content_ltks"]
    assert chunks[0].metadata["position_int"] == "[[1, 10, 200, 30, 80]]"
    assert chunks[0].metadata["content_with_weight"].startswith("34.【马原】唯物论")
    assert "mom_with_weight" in chunks[0].metadata
    assert chunks[0].metadata["mom_id"]
    assert "客观规律" in chunks[0].metadata["mom_with_weight"]


def test_build_chunks_book_parser_can_merge_small_neighbor_sections_for_pdf() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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
    assert chunks[0].metadata["chunker"] == "zhishu-pdf-book"
    assert "第一章" in chunks[0].metadata["content_with_weight"]
    assert "第二章" in chunks[0].metadata["content_with_weight"]
    assert "第三段。" in chunks[0].metadata["content_with_weight"]


def test_build_chunks_book_chunk_method_alias_uses_book_dispatch() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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
    assert chunks[0].metadata["chunker"] == "zhishu-pdf-book"


def test_build_chunks_paper_parser_groups_preamble_with_first_section() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.PROCESSING,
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
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"zhishu-pdf-paper"}
    assert chunks[0].text == "Paper Title\nAbstract\n1 Introduction\n摘要内容。\n引言内容。"
    assert chunks[0].section_path == ["Paper Title", "Abstract", "1 Introduction"]
    assert chunks[1].text == "2 Method\n方法内容。"
    assert "Abstract" not in chunks[1].text


def test_build_chunks_paper_chunk_method_alias_uses_paper_dispatch() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.PROCESSING,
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
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"zhishu-pdf-paper"}


def test_build_chunks_paper_parser_keeps_subsections_with_parent_section() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="paper.pdf",
        language="en",
        markdown_body=(
            "Paper Title\n\nAbstract\n\nAbstract body.\n\n1 Introduction\n\nIntro body."
            "\n\n1.1 Background\n\nBackground body.\n\n2 Method\n\nMethod body."
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="Paper Title",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 20]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="heading",
                text="Abstract",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="Abstract body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 40]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="1 Introduction",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 41, 50]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="Intro body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 60]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="heading",
                text="1.1 Background",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 61, 70]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="Background body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 80]]},
            ),
            DocumentBlock(
                block_id="b0008",
                block_type="heading",
                text="2 Method",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 81, 90]]},
            ),
            DocumentBlock(
                block_id="b0009",
                block_type="paragraph",
                text="Method body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 91, 100]]},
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
    assert chunks[0].metadata["chunker"] == "zhishu-pdf-paper"
    assert "1 Introduction" in chunks[0].text
    assert "1.1 Background" in chunks[0].text
    assert "Background body." in chunks[0].text
    assert "2 Method" not in chunks[0].text
    assert chunks[1].text == "2 Method\nMethod body."


def test_build_chunks_paper_parser_keeps_dotted_subsections_with_parent_section() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="paper.pdf",
        language="en",
        markdown_body=(
            "Paper Title\n\nAbstract\n\nAbstract body.\n\n1 Introduction\n\nIntro body."
            "\n\n2 Related Work\n\nRelated work body."
            "\n\n2.1. Prior Systems\n\nPrior systems body."
            "\n\n3 Method\n\nMethod body."
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="Paper Title",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 20]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="heading",
                text="Abstract",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="Abstract body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 40]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="1 Introduction",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 41, 50]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="Intro body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 60]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="heading",
                text="2 Related Work",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 61, 70]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="Related work body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 80]]},
            ),
            DocumentBlock(
                block_id="b0008",
                block_type="heading",
                text="2.1. Prior Systems",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 81, 90]]},
            ),
            DocumentBlock(
                block_id="b0009",
                block_type="paragraph",
                text="Prior systems body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 91, 100]]},
            ),
            DocumentBlock(
                block_id="b0010",
                block_type="heading",
                text="3 Method",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 101, 110]]},
            ),
            DocumentBlock(
                block_id="b0011",
                block_type="paragraph",
                text="Method body.",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 111, 120]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "paper"},
    )

    assert len(chunks) == 3
    assert "2 Related Work" in chunks[1].text
    assert "2.1. Prior Systems" in chunks[1].text
    assert "Prior systems body." in chunks[1].text
    assert chunks[2].text == "3 Method\nMethod body."


def test_build_chunks_book_parser_uses_hierarchical_merge_for_nested_headings() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="book.pdf",
        uri="file:///tmp/book.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="book.pdf",
        language="zh",
        markdown_body=(
            "# 第一章\n\n## 一、概述\n\n概述内容。"
            "\n\n### （一）背景\n\n背景内容。"
            "\n\n### （二）目标\n\n目标内容。"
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
                block_type="heading",
                text="一、概述",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="概述内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 40]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="（一）背景",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 41, 50]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="背景内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 60]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="heading",
                text="（二）目标",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 61, 70]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="目标内容。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 80]]},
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
    assert chunks[0].metadata["chunker"] == "zhishu-pdf-book"
    assert "第一章" in chunks[0].text
    assert "一、概述" in chunks[0].text
    assert "（一）背景" in chunks[0].text
    assert "（二）目标" in chunks[0].text


def test_build_chunks_book_parser_does_not_treat_section_layout_body_as_heading() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="book.pdf",
        uri="file:///tmp/book.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="book.pdf",
        language="zh",
        markdown_body="# 第一章\n\n这是一段正文，不是标题。\n\n第二段正文。",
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
                text="这是一段正文，不是标题。",
                page_no=1,
                metadata={"layout_type": "section_text", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="第二段正文。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 40]]},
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
    assert chunks[0].section_path == ["第一章"]
    assert "这是一段正文，不是标题。" in chunks[0].text
    assert "第二段正文。" in chunks[0].text


def test_build_chunks_book_parser_does_not_split_same_section_into_headingless_tail() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="book.pdf",
        uri="file:///tmp/book.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    long_para_1 = " ".join(["alpha"] * 400)
    long_para_2 = " ".join(["beta"] * 400)
    long_para_3 = " ".join(["gamma"] * 400)
    long_para_4 = " ".join(["delta"] * 400)
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="book.pdf",
        language="en",
        markdown_body=f"1 Intro\n\n{long_para_1}\n\n{long_para_2}\n\n{long_para_3}\n\n{long_para_4}",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="1 Intro",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 20]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text=long_para_1,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text=long_para_2,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 40]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text=long_para_3,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 41, 50]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text=long_para_4,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 60]]},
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
    assert chunks[0].text.startswith("1 Intro\n")
    assert "delta delta delta" in chunks[0].text


def test_build_chunks_book_parser_merges_short_child_sections_into_parent_chunk() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="book.pdf",
        uri="file:///tmp/book.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    system_overview = " ".join(["system"] * 60)
    etl_summary = " ".join(["etl"] * 60)
    indexing_summary = " ".join(["indexing"] * 60)
    corpus_details = " ".join(["corpus"] * 80)
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="book.pdf",
        language="en",
        markdown_body=(
            f"2 Methods\n\n2.1 System\n\n{system_overview}"
            f"\n\n2.1.1 ETL Pipeline\n\n{etl_summary}"
            f"\n\n2.1.2 Indexing Pipeline\n\n{indexing_summary}"
            f"\n\n2.2 Corpus\n\n{corpus_details}"
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="2 Methods",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 10, 20]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="heading",
                text="2.1 System",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text=system_overview,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 40]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="2.1.1 ETL Pipeline",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 41, 50]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text=etl_summary,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 51, 60]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="heading",
                text="2.1.2 Indexing Pipeline",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 61, 70]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text=indexing_summary,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 80]]},
            ),
            DocumentBlock(
                block_id="b0008",
                block_type="heading",
                text="2.2 Corpus",
                page_no=1,
                metadata={"layout_type": "title", "position_int": [[1, 10, 100, 81, 90]]},
            ),
            DocumentBlock(
                block_id="b0009",
                block_type="paragraph",
                text=corpus_details,
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 91, 100]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "book"},
    )

    assert len(chunks) == 2
    assert "2.1 System" in chunks[0].text
    assert "2.1.1 ETL Pipeline" in chunks[0].text
    assert "2.1.2 Indexing Pipeline" in chunks[0].text
    assert "2.2 Corpus" not in chunks[0].text
    assert chunks[1].text.startswith("2.2 Corpus\n")


def test_build_chunks_explicit_naive_parser_keeps_heading_rich_pdf_on_naive_path() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"zhishu-pdf-naive"}
    assert chunks[0].metadata["mom_id"] == chunks[1].metadata["mom_id"]
    assert chunks[0].metadata["content_with_weight"].startswith("第一章")
    assert chunks[0].metadata["mom_with_weight"].startswith("第一章")
    assert "第二章" in chunks[2].metadata["content_with_weight"]


def test_build_chunks_default_pdf_dispatch_keeps_heading_rich_pdf_on_naive_path() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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
    assert {chunk.metadata["chunker"] for chunk in chunks} == {"zhishu-pdf-naive"}
    assert chunks[0].metadata["mom_id"] == chunks[1].metadata["mom_id"]
    assert [chunk.text for chunk in chunks] == [chunk.text for chunk in explicit_naive_chunks]
    assert [chunk.metadata["content_with_weight"] for chunk in chunks] == [
        chunk.metadata["content_with_weight"] for chunk in explicit_naive_chunks
    ]


def test_build_chunks_pdf_emits_separate_text_and_media_chunks() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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


def test_build_chunks_pdf_layout_noise_blocks_are_excluded_from_main_text_chunk() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body=(
            "# 第一章\n\n"
            "页眉提示\n\n"
            "正文第一段。\n\n"
            "页码 12\n\n"
            "侧栏批注\n\n"
            "正文第二段。\n\n"
            "页脚说明\n\n"
            "<table><tr><td>表格值</td></tr></table>\n\n"
            "**Figure:** 插图说明"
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
                text="页眉提示",
                page_no=1,
                metadata={"layout_type": "header", "position_int": [[1, 10, 100, 21, 30]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="正文第一段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 31, 45]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text="页码 12",
                page_no=1,
                metadata={"layout_type": "page_number", "position_int": [[1, 10, 100, 46, 52]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="侧栏批注",
                page_no=1,
                metadata={"layout_type": "aside_text", "position_int": [[1, 10, 100, 53, 62]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="paragraph",
                text="正文第二段。",
                page_no=1,
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 63, 78]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="页脚说明",
                page_no=1,
                metadata={"layout_type": "footer", "position_int": [[1, 10, 100, 79, 88]]},
            ),
            DocumentBlock(
                block_id="b0008",
                block_type="table",
                text="表格值",
                markdown="<table><tr><td>表格值</td></tr></table>",
                page_no=1,
                metadata={
                    "layout_type": "table",
                    "position_int": [[1, 10, 100, 89, 100]],
                    "table_html": "<table><tr><td>表格值</td></tr></table>",
                },
            ),
            DocumentBlock(
                block_id="b0009",
                block_type="figure",
                text="插图说明",
                markdown="**Figure:** 插图说明",
                page_no=1,
                metadata={
                    "layout_type": "figure",
                    "position_int": [[1, 10, 100, 101, 112]],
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

    text_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "text")
    table_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "table")
    image_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "image")

    assert text_chunk.block_ids == ["b0003", "b0006"]
    assert "正文第一段。" in text_chunk.text
    assert "正文第二段。" in text_chunk.text
    assert "页眉提示" not in text_chunk.text
    assert "页码 12" not in text_chunk.text
    assert "侧栏批注" not in text_chunk.text
    assert "页脚说明" not in text_chunk.text

    assert table_chunk.block_ids == ["b0008"]
    assert table_chunk.text == "表格值"
    assert image_chunk.block_ids == ["b0009"]
    assert image_chunk.text == "插图说明"


def test_build_chunks_pdf_image_blocks_are_materialized_as_media_chunks() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n正文段落。\n\n![图像说明](images/fig-1.png)",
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
                block_type="image",
                text="图像说明",
                markdown="![图像说明](images/fig-1.png)",
                page_no=1,
                asset_refs=["fig-1.png"],
                metadata={
                    "layout_type": "image",
                    "position_int": [[1, 10, 100, 41, 60]],
                    "figure_kind": "photo",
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

    assert len(chunks) == 2

    text_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "text")
    image_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "image")

    assert text_chunk.block_ids == ["b0002"]
    assert "图像说明" not in text_chunk.text

    assert image_chunk.block_ids == ["b0003"]
    assert image_chunk.text == "图像说明"
    assert image_chunk.metadata["media_block_type"] == "image"
    assert image_chunk.metadata["doc_type_kwd"] == "image"
    assert image_chunk.metadata["asset_refs"] == ["fig-1.png"]


def test_build_chunks_uses_grouping_rules_for_mineru_native_types() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.PROCESSING,
        tags=[],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="paper.pdf",
        language="en",
        markdown_body="# Title\n\n正文\n\nTable\n\nEq",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="Title",
                page_no=1,
                metadata={"layout_type": "text", "text_level": 1, "position_int": [[1, 1, 10, 1, 2]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="ref_text",
                text="正文引用。",
                page_no=1,
                metadata={"layout_type": "ref_text", "position_int": [[1, 1, 10, 3, 4]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="table",
                text="<table><tr><td>1</td></tr></table>",
                page_no=1,
                metadata={"layout_type": "table", "table_body": "<table><tr><td>1</td></tr></table>", "position_int": [[1, 1, 10, 5, 6]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="chart",
                text="| A | B |",
                page_no=1,
                metadata={"layout_type": "chart", "position_int": [[1, 1, 10, 7, 8]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="equation",
                text="$$x=1$$",
                page_no=1,
                metadata={"layout_type": "equation", "position_int": [[1, 1, 10, 9, 10]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="page_number",
                text="1",
                page_no=1,
                metadata={"layout_type": "page_number", "position_int": [[1, 1, 10, 11, 12]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "paper"},
    )

    text_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "text")
    media_block_types = sorted(
        chunk.metadata["media_block_type"]
        for chunk in chunks
        if chunk.metadata["doc_type"] != "text"
    )

    assert "正文引用。" in text_chunk.text
    assert "$$x=1$$" not in text_chunk.text
    assert "| A | B |" not in text_chunk.text
    assert "1" not in text_chunk.text
    assert media_block_types == ["chart", "equation", "table"]
    table_chunk = next(chunk for chunk in chunks if chunk.metadata.get("media_block_type") == "table")
    assert table_chunk.metadata["table_html"] == "<table><tr><td>1</td></tr></table>"


def test_build_chunks_pdf_page_number_like_layout_noise_is_excluded_from_main_text_chunk() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
        tags=["pdf"],
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n运行页眉\n\n正文内容。\n\n第 3 页\n\n边栏提示\n\n补充正文。\n\n页面底注",
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="第一章",
                page_no=3,
                metadata={"layout_type": "title", "position_int": [[3, 10, 100, 10, 20]]},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="运行页眉",
                page_no=3,
                metadata={"layout_type": "running_header", "position_int": [[3, 10, 100, 21, 28]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="正文内容。",
                page_no=3,
                metadata={"layout_type": "body_text", "position_int": [[3, 10, 100, 29, 42]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text="第 3 页",
                page_no=3,
                metadata={"layout_type": "page-number", "position_int": [[3, 10, 100, 43, 48]]},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="边栏提示",
                page_no=3,
                metadata={"layout_type": "aside-note", "position_int": [[3, 10, 100, 49, 58]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="paragraph",
                text="补充正文。",
                page_no=3,
                metadata={"layout_type": "text", "position_int": [[3, 10, 100, 59, 72]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="paragraph",
                text="页面底注",
                page_no=3,
                metadata={"layout_type": "page_footer", "position_int": [[3, 10, 100, 73, 80]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "naive"},
    )

    text_chunk = next(chunk for chunk in chunks if chunk.metadata["doc_type"] == "text")

    assert text_chunk.block_ids == ["b0003", "b0006"]
    assert "正文内容。" in text_chunk.text
    assert "补充正文。" in text_chunk.text
    assert "运行页眉" not in text_chunk.text
    assert "第 3 页" not in text_chunk.text
    assert "边栏提示" not in text_chunk.text
    assert "页面底注" not in text_chunk.text


def test_build_chunks_does_not_materialize_parent_for_unsplit_child() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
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
            "chunker": "zhishu-pdf-naive",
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


def test_build_chunks_naive_pdf_keeps_front_matter_out_of_first_body_section() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body=(
            "# 2025年考研\n\n"
            "# 政治冲刺课程名师辅导系列讲义\n\n"
            "X02《分析题押题之仿真手写模板》\n\n"
            "# 张修齐\n\n"
            "#系列讲义目录#\n\n"
            "《分析题押题终极预测》X01\n\n"
            "# 34.【马原】唯物论&辩证法\n\n"
            "（1）正确认识和把握主观能动性和客观规律性的关系。"
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="2025年考研",
                page_no=1,
                section_path=["2025年考研"],
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 10, 25]], "text_level": 1},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="heading",
                text="政治冲刺课程名师辅导系列讲义",
                page_no=1,
                section_path=["政治冲刺课程名师辅导系列讲义"],
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 26, 40]], "text_level": 1},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="paragraph",
                text="X02《分析题押题之仿真手写模板》",
                page_no=1,
                section_path=["政治冲刺课程名师辅导系列讲义"],
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 41, 55]]},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="heading",
                text="张修齐",
                page_no=1,
                section_path=["张修齐"],
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 56, 70]], "text_level": 1},
            ),
            DocumentBlock(
                block_id="b0005",
                block_type="paragraph",
                text="#系列讲义目录#",
                page_no=1,
                section_path=["张修齐"],
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 71, 85]]},
            ),
            DocumentBlock(
                block_id="b0006",
                block_type="paragraph",
                text="《分析题押题终极预测》X01",
                page_no=1,
                section_path=["张修齐"],
                metadata={"layout_type": "text", "position_int": [[1, 10, 100, 86, 100]]},
            ),
            DocumentBlock(
                block_id="b0007",
                block_type="heading",
                text="34.【马原】唯物论&辩证法",
                page_no=2,
                section_path=["34.【马原】唯物论&辩证法"],
                metadata={"layout_type": "text", "position_int": [[2, 10, 100, 10, 25]], "text_level": 1},
            ),
            DocumentBlock(
                block_id="b0008",
                block_type="paragraph",
                text="（1）正确认识和把握主观能动性和客观规律性的关系。",
                page_no=2,
                section_path=["34.【马原】唯物论&辩证法"],
                metadata={"layout_type": "text", "position_int": [[2, 10, 100, 26, 55]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "naive"},
    )

    assert len(chunks) == 2
    assert chunks[0].page_no == 1
    assert "系列讲义目录" in chunks[0].text
    assert "34.【马原】唯物论&辩证法" not in chunks[0].text
    assert chunks[1].section_path == ["34.【马原】唯物论&辩证法"]
    assert chunks[1].text.startswith("34.【马原】唯物论&辩证法")


def test_build_chunks_naive_pdf_does_not_merge_neighbor_main_sections() -> None:
    source = Source(
        source_id="src_pdf",
        kb_id="topic_001",
        space_id="space_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.PROCESSING,
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body=(
            "# 34.【马原】唯物论&辩证法\n\n"
            "（1）正确认识和把握主观能动性和客观规律性的关系。\n\n"
            "# 34.【马原】认识论\n\n"
            "（1）实践的观点是马克思主义的基本观点。"
        ),
        blocks=[
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text="34.【马原】唯物论&辩证法",
                page_no=2,
                section_path=["34.【马原】唯物论&辩证法"],
                metadata={"layout_type": "text", "position_int": [[2, 10, 100, 10, 25]], "text_level": 1},
            ),
            DocumentBlock(
                block_id="b0002",
                block_type="paragraph",
                text="（1）正确认识和把握主观能动性和客观规律性的关系。",
                page_no=2,
                section_path=["34.【马原】唯物论&辩证法"],
                metadata={"layout_type": "text", "position_int": [[2, 10, 100, 26, 55]]},
            ),
            DocumentBlock(
                block_id="b0003",
                block_type="heading",
                text="34.【马原】认识论",
                page_no=3,
                section_path=["34.【马原】认识论"],
                metadata={"layout_type": "text", "position_int": [[3, 10, 100, 10, 25]], "text_level": 1},
            ),
            DocumentBlock(
                block_id="b0004",
                block_type="paragraph",
                text="（1）实践的观点是马克思主义的基本观点。",
                page_no=3,
                section_path=["34.【马原】认识论"],
                metadata={"layout_type": "text", "position_int": [[3, 10, 100, 26, 55]]},
            ),
        ],
    )

    chunks = build_chunks(
        source=source,
        document=document,
        max_chars=512,
        parser_config={"parser_id": "naive"},
    )

    assert len(chunks) == 2
    assert chunks[0].section_path == ["34.【马原】唯物论&辩证法"]
    assert "34.【马原】认识论" not in chunks[0].text
    assert chunks[1].section_path == ["34.【马原】认识论"]
    assert "主观能动性" not in chunks[1].text
