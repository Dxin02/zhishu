from zhishu.application.retrieval.preview import preview_topic_retrieval
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


class _FakeEmbeddingProvider:
    def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]


class _FakeVectorStore:
    def search_dense(self, **kwargs) -> list[dict]:
        return [
            {
                "chunk_id": "chunk_dense",
                "source_id": "src_001",
                "topic_id": kwargs["topic_id"],
                "score": 0.91,
            }
        ]

    def search_sparse(self, **kwargs) -> list[dict]:
        return [
            {
                "chunk_id": "chunk_sparse",
                "source_id": "src_001",
                "topic_id": kwargs["topic_id"],
                "score": 3.5,
            }
        ]

    def hybrid_search(self, **kwargs) -> list[dict]:
        return [
            {
                "chunk_id": "chunk_dense",
                "source_id": "src_001",
                "topic_id": kwargs["topic_id"],
                "score": 0.99,
            }
        ]


def test_preview_topic_retrieval_includes_query_analysis_and_rerank_debug(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="RAG 学习", description="", tags=[])
    source = Source(
        source_id="src_001",
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="RAGFlow.pdf",
        uri="file:///tmp/ragflow.pdf",
        status=SourceStatus.CHUNKED,
        tags=["rag"],
    )
    store.save_source(source)
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="chunk_dense",
                source_id=source.source_id,
                topic_id=topic.topic_id,
                text="混合检索融合语义和关键词证据。",
                title=source.title,
                section_path=["RAG"],
                block_ids=["b0001"],
                page_no=1,
                tags=["rag"],
                citation_anchor="p1#b0001",
                metadata={
                    "source_type": "pdf",
                    "content_with_weight": "RAG\n混合检索融合语义和关键词证据。",
                    "content_ltks": "混 合 检 索 融 合 语 义 关 键 词 证 据",
                },
            ),
            Chunk(
                chunk_id="chunk_sparse",
                source_id=source.source_id,
                topic_id=topic.topic_id,
                text="稀疏检索命中关键词。",
                title=source.title,
                section_path=["RAG"],
                block_ids=["b0002"],
                page_no=1,
                tags=["rag"],
                citation_anchor="p1#b0002",
                metadata={
                    "source_type": "pdf",
                    "content_with_weight": "RAG\n稀疏检索命中关键词。",
                    "content_ltks": "稀 疏 检 索 命 中 关 键 词",
                },
            ),
        ],
    )

    payload = preview_topic_retrieval(
        store=store,
        topic_id=topic.topic_id,
        query="混合检索",
        top_k=2,
        tags=["rag"],
        source_ids=["src_001"],
        retrieval_mode="milvus",
        embedding_provider=_FakeEmbeddingProvider(),
        vector_store=_FakeVectorStore(),
    )

    assert payload["query_analysis"]["original_query"] == "混合检索"
    assert payload["query_analysis"]["rewritten_query"] == "混合检索"
    assert "混合" in payload["query_analysis"]["keywords"]
    assert payload["index"]["debug"]["fused_candidates"]
    assert payload["index"]["debug"]["page_candidates"]
