import json

from zhishu.application.retrieval.preview import _merge_ranked_hits, preview_space_retrieval
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import build_search_filter, chunk_to_milvus_entity


def test_merge_ranked_hits_prefers_rerank_score_when_present() -> None:
    payloads = [
        {
            "reranked_hits": [
                {
                    "chunk_id": "heading_only",
                    "score": 0.61,
                    "rerank_score": 0.48,
                    "vector_similarity": 0.61,
                    "term_similarity": 0.0,
                },
                {
                    "chunk_id": "intro",
                    "score": 0.41,
                    "rerank_score": 0.73,
                    "vector_similarity": 0.41,
                    "term_similarity": 0.0,
                },
            ]
        }
    ]

    merged = _merge_ranked_hits(payloads, "reranked_hits", top_k=5)

    assert [item["chunk_id"] for item in merged] == ["intro", "heading_only"]


def test_merge_ranked_hits_preserves_explicit_kb_and_space_ids() -> None:
    payloads = [
        {
            "reranked_hits": [
                {
                    "chunk_id": "intro",
                    "score": 0.41,
                    "rerank_score": 0.73,
                    "vector_similarity": 0.41,
                    "term_similarity": 0.0,
                    "kb_id": "kb_ai",
                    "space_id": "space_lab",
                }
            ]
        }
    ]

    merged = _merge_ranked_hits(payloads, "reranked_hits", top_k=5)

    assert merged[0]["kb_id"] == "kb_ai"
    assert merged[0]["space_id"] == "space_lab"


def test_preview_space_retrieval_public_payload_uses_kb_and_space_ids(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="Lab")
    kb = store.create_default_kb(space_id=space.space_id)
    source = Source(
        source_id="src_001",
        kb_id=kb.kb_id,
        space_id=space.space_id,
        source_type=SourceType.MARKDOWN,
        title="Hybrid RAG",
        uri="memory://rag.md",
        status=SourceStatus.READY,
    )
    store.save_source(source)
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="chunk_001",
                source_id=source.source_id,
                kb_id=kb.kb_id,
                space_id=space.space_id,
                text="Hybrid retrieval combines dense vectors and sparse keyword signals.",
                title=source.title,
                metadata={"source_type": "markdown", "doc_type": "text"},
            )
        ],
    )

    payload = preview_space_retrieval(
        store=store,
        space_id=space.space_id,
        kb_ids=[kb.kb_id],
        query="hybrid retrieval",
        retrieval_mode="lexical",
    )
    encoded = json.dumps(payload, ensure_ascii=False)

    assert "topic_id" not in encoded
    assert payload["reranked_hits"][0]["kb_id"] == kb.kb_id
    assert payload["reranked_hits"][0]["space_id"] == space.space_id


def test_preview_space_retrieval_keeps_table_chunks_in_results(tmp_path) -> None:
    store = FileStore(tmp_path)
    space = store.create_space(name="Lab")
    kb = store.create_default_kb(space_id=space.space_id)
    source = Source(
        source_id="src_001",
        kb_id=kb.kb_id,
        space_id=space.space_id,
        source_type=SourceType.PDF,
        title="Results Table",
        uri="file:///tmp/table.pdf",
        status=SourceStatus.READY,
    )
    store.save_source(source)
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="chunk_table_001",
                source_id=source.source_id,
                kb_id=kb.kb_id,
                space_id=space.space_id,
                text="<table><tr><td>DFlash</td><td>2.4x</td></tr></table>",
                title=source.title,
                section_path=["Results"],
                metadata={
                    "source_type": "pdf",
                    "doc_type": "table",
                    "table_html": "<table><tr><td>DFlash</td><td>2.4x</td></tr></table>",
                    "content_ltks": "dflash 2.4x result speedup",
                },
            )
        ],
    )

    payload = preview_space_retrieval(
        store=store,
        space_id=space.space_id,
        kb_ids=[kb.kb_id],
        query="DFlash 2.4x",
        retrieval_mode="lexical",
    )

    assert payload["reranked_hits"]
    assert payload["reranked_hits"][0]["chunk_id"] == "chunk_table_001"
    assert payload["reranked_hits"][0]["metadata"]["doc_type"] == "table"


def test_chunk_to_milvus_entity_includes_kb_and_space_ids() -> None:
    chunk = Chunk(
        chunk_id="chunk_001",
        source_id="src_001",
        kb_id="kb_ai",
        space_id="space_lab",
        text="RAG 需要同时处理语义召回和关键词召回。",
        title="Hybrid RAG Notes",
        section_path=["RAG", "Hybrid"],
        block_ids=["b0001"],
        page_no=3,
        tags=["rag", "agent"],
        citation_anchor="p3#b0001",
        metadata={"source_type": "markdown", "language": "zh"},
    )

    entity = chunk_to_milvus_entity(chunk=chunk, dense_vector=[0.1, 0.2, 0.3])

    assert entity["topic_id"] == "kb_ai"
    assert entity["kb_id"] == "kb_ai"
    assert entity["space_id"] == "space_lab"


def test_build_search_filter_includes_kb_and_space_constraints() -> None:
    expr = build_search_filter(
        kb_id="kb_ai",
        space_id="space_lab",
        tags=["rag", "agent"],
        source_ids=["src_001", "src_002"],
    )

    assert expr is not None
    assert 'kb_id == "kb_ai"' in expr
    assert 'space_id == "space_lab"' in expr
    assert 'ARRAY_CONTAINS_ANY(tags, ["rag", "agent"])' in expr
    assert 'source_id in ["src_001", "src_002"]' in expr
