import pytest

from zhishu.application.retrieval.indexing import index_source_chunks
from zhishu.core.errors import NotFoundError
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import Source, SourceStatus, SourceType
from zhishu.infrastructure.storage.file_store import FileStore


class _FakeEmbeddingProvider:
    def __init__(self) -> None:
        self.document_calls: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.document_calls.append(texts)
        return [[float(index), 1.0] for index, _ in enumerate(texts, start=1)]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.upsert_calls: list[dict] = []

    def upsert_chunks(self, *, topic_id: str, entities: list[dict]) -> dict:
        self.upsert_calls.append({"topic_id": topic_id, "entities": entities})
        return {"collection_name": f"zhishu_{topic_id}", "entity_count": len(entities)}


def test_index_source_chunks_embeds_chunks_and_marks_source_indexed(tmp_path) -> None:
    store = FileStore(tmp_path)
    source = Source(
        source_id="src_001",
        topic_id="topic_ai",
        source_type=SourceType.MARKDOWN,
        title="Hybrid RAG",
        uri="memory://hybrid-rag.md",
        status=SourceStatus.CHUNKED,
        tags=["rag"],
    )
    store.save_source(source)
    store.save_chunks(
        source.source_id,
        [
            Chunk(
                chunk_id="chunk_001",
                source_id=source.source_id,
                topic_id=source.topic_id,
                text="稠密向量负责语义召回。",
                title=source.title,
                tags=["rag"],
                citation_anchor="b0001",
                metadata={"source_type": "markdown"},
            ),
            Chunk(
                chunk_id="chunk_002",
                source_id=source.source_id,
                topic_id=source.topic_id,
                text="稀疏检索负责关键词匹配。",
                title=source.title,
                tags=["rag"],
                citation_anchor="b0002",
                metadata={"source_type": "markdown"},
            ),
        ],
    )
    embedding_provider = _FakeEmbeddingProvider()
    vector_store = _FakeVectorStore()

    result = index_source_chunks(
        store=store,
        source_id=source.source_id,
        embedding_provider=embedding_provider,
        vector_store=vector_store,
    )

    assert embedding_provider.document_calls == [
        ["稠密向量负责语义召回。", "稀疏检索负责关键词匹配。"]
    ]
    assert vector_store.upsert_calls[0]["topic_id"] == "topic_ai"
    assert vector_store.upsert_calls[0]["entities"][0]["dense_vector"] == [1.0, 1.0]
    assert vector_store.upsert_calls[0]["entities"][1]["chunk_id"] == "chunk_002"
    assert result.source_id == "src_001"
    assert result.indexed_chunk_count == 2
    assert result.collection_name == "zhishu_topic_ai"
    assert store.get_source(source.source_id).status == SourceStatus.INDEXED


def test_index_source_chunks_raises_for_missing_source(tmp_path) -> None:
    with pytest.raises(NotFoundError, match="Source not found"):
        index_source_chunks(
            store=FileStore(tmp_path),
            source_id="missing",
            embedding_provider=_FakeEmbeddingProvider(),
            vector_store=_FakeVectorStore(),
        )
