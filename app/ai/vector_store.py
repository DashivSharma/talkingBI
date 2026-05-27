"""Vendor-neutral vector store interface used by metadata retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VectorRecord:
    record_id: str
    text: str
    embedding: list[float]
    metadata: dict


class VectorStore(Protocol):
    async def upsert(self, namespace: str, records: list[VectorRecord]) -> None:
        ...

    async def search(self, namespace: str, query_embedding: list[float], top_k: int) -> list[VectorRecord]:
        ...


class InMemoryVectorStore:
    """Default implementation that keeps vector integration vendor-neutral."""

    def __init__(self) -> None:
        self._namespaces: dict[str, list[VectorRecord]] = {}

    async def upsert(self, namespace: str, records: list[VectorRecord]) -> None:
        existing = {record.record_id: record for record in self._namespaces.get(namespace, [])}
        for record in records:
            existing[record.record_id] = record
        self._namespaces[namespace] = list(existing.values())

    async def search(self, namespace: str, query_embedding: list[float], top_k: int) -> list[VectorRecord]:
        records = self._namespaces.get(namespace, [])
        ranked = sorted(
            records,
            key=lambda record: _cosine_similarity(query_embedding, record.embedding),
            reverse=True,
        )
        return ranked[:top_k]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    numerator = sum(x * y for x, y in zip(a, b))
    a_norm = sum(x * x for x in a) ** 0.5
    b_norm = sum(y * y for y in b) ** 0.5
    if a_norm == 0 or b_norm == 0:
        return 0.0
    return numerator / (a_norm * b_norm)
