"""Embedding provider adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(slots=True)
class EmbeddingInput:
    modality: str
    text: str = ""
    image_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    chunk_id: str = ""
    source_id: str = ""


@runtime_checkable
class EmbeddingProvider(Protocol):
    """检索链路依赖的最小 embedding 能力。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量向量化文档 chunk。"""

    def embed_query(self, text: str) -> list[float]:
        """向量化用户查询。"""

    def embed_items(self, items: list[EmbeddingInput]) -> list[list[float]]:
        """批量向量化带模态信息的检索项。"""
