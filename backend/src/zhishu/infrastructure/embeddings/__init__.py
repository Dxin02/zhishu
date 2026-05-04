"""Embedding provider adapters."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    """检索链路依赖的最小 embedding 能力。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量向量化文档 chunk。"""

    def embed_query(self, text: str) -> list[float]:
        """向量化用户查询。"""
