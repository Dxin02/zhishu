from zhishu.application.ingestion.web import normalize_web_html
from zhishu.domain.sources import Source, SourceStatus, SourceType


def test_normalize_web_html_extracts_readable_blocks() -> None:
    source = Source(
        source_id="src_web",
        topic_id="topic_001",
        source_type=SourceType.WEB,
        title="Example",
        uri="https://example.com/rag",
        status=SourceStatus.CREATED,
    )

    document = normalize_web_html(
        source=source,
        html_body="""
        <html>
          <head><title>Hybrid RAG Guide</title></head>
          <body>
            <article>
              <h1>Hybrid RAG</h1>
              <p>向量检索适合语义召回。</p>
              <ul><li>稀疏检索适合关键词</li><li>重排提升证据质量</li></ul>
            </article>
          </body>
        </html>
        """,
    )

    assert document.title == "Hybrid RAG Guide"
    assert document.metadata["parser"] == "readability"
    assert any(block.block_type == "list" for block in document.blocks)
    assert "向量检索" in document.markdown_body

