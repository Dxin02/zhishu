"""资料 chunks 建索引用例。

这一层把“已经完成切片的资料”接到 embedding provider 和 vector store：
FileStore 负责读写本地真相源，EmbeddingProvider 负责向量化，VectorStore 负责外部索引。
它不关心 HTTP、MinerU、Milvus SDK 细节，因此后面可以被 API、job resume 或批量导入复用。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from zhishu.core.errors import NotFoundError, ZhishuError
from zhishu.core.time import utc_now
from zhishu.domain.chunks import Chunk
from zhishu.domain.sources import SourceStatus
from zhishu.infrastructure.embeddings import EmbeddingProvider
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import chunk_to_milvus_entity


class VectorStore(Protocol):
    """索引用例依赖的最小向量库能力。"""

    def upsert_chunks(self, *, topic_id: str, entities: list[dict]) -> dict:
        """写入或覆盖当前 source 的 chunk entities。"""


@dataclass(slots=True)
class IndexingResult:
    source_id: str
    topic_id: str
    indexed_chunk_count: int
    collection_name: str


def index_source_chunks(
    *,
    store: FileStore,
    source_id: str,
    embedding_provider: EmbeddingProvider,
    vector_store: VectorStore,
) -> IndexingResult:
    """把某个 source 的 chunks 建入向量库。

    这里故意要求 source 已经有 chunks：索引阶段只处理向量化和 upsert，不隐式触发解析或切片。
    这样失败恢复时能清楚地从 `chunked -> indexed` 继续，而不是重新抓取/解析资料。
    """

    source = store.get_source(source_id)
    if source is None:
        raise NotFoundError("Source not found")

    chunks = store.get_chunks(source_id)
    searchable_chunks = [chunk for chunk in chunks if int(chunk.available_int) == 1]
    if not searchable_chunks:
        raise ZhishuError("Source has no chunks to index")

    vectors = embedding_provider.embed_documents([chunk.text for chunk in searchable_chunks])
    if len(vectors) != len(searchable_chunks):
        raise ZhishuError("Embedding provider returned a mismatched vector count")

    entities = [
        chunk_to_milvus_entity(chunk=chunk, dense_vector=vector)
        for chunk, vector in zip(searchable_chunks, vectors, strict=True)
    ]
    result = vector_store.upsert_chunks(topic_id=source.topic_id, entities=entities)

    source.status = SourceStatus.INDEXED
    source.updated_at = utc_now()
    store.save_source(source)

    return IndexingResult(
        source_id=source.source_id,
        topic_id=source.topic_id,
        indexed_chunk_count=len(chunks),
        collection_name=str(result.get("collection_name", "")),
    )


def build_entities_for_chunks(
    *,
    chunks: list[Chunk],
    vectors: list[list[float]],
) -> list[dict]:
    """测试和批处理可复用的纯转换函数。"""

    if len(chunks) != len(vectors):
        raise ZhishuError("Chunk/vector count mismatch")
    return [
        chunk_to_milvus_entity(chunk=chunk, dense_vector=vector)
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
