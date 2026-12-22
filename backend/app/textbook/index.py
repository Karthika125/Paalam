"""Local FAISS vector index with simple disk persistence per chapter."""

import json
import os
from pathlib import Path
from typing import Optional

import faiss
import numpy as np

from .schemas import ChunkRecord


class IndexCorruptError(RuntimeError):
    """Raised when a persisted chapter vector index is missing or unreadable."""


class ChapterVectorIndex:
    """Exact cosine-similarity vector index (FAISS IndexFlatIP over L2-normalized vectors)."""

    _INDEX_FILE = "index.faiss"
    _CHUNKS_FILE = "chunks.json"

    def __init__(self, index: Optional[faiss.IndexFlatIP] = None, chunks: Optional[list[ChunkRecord]] = None) -> None:
        self._index = index
        self.chunks: list[ChunkRecord] = chunks or []

    @property
    def is_empty(self) -> bool:
        return self._index is None or self._index.ntotal == 0 or not self.chunks

    @property
    def dimension(self) -> int:
        if self._index is None:
            return 0
        return int(self._index.d)

    @classmethod
    def build(cls, vectors: np.ndarray, chunks: list[ChunkRecord]) -> "ChapterVectorIndex":
        if len(chunks) == 0 or vectors.size == 0:
            return cls(index=None, chunks=[])
        arr = np.ascontiguousarray(vectors, dtype=np.float32)
        if arr.ndim != 2 or arr.shape[0] != len(chunks) or arr.shape[1] == 0:
            raise ValueError(
                f"Vector matrix shape {arr.shape} does not match chunk count {len(chunks)}."
            )
        index = faiss.IndexFlatIP(arr.shape[1])
        index.add(arr)
        return cls(index=index, chunks=list(chunks))

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        chunks_path = directory / self._CHUNKS_FILE
        chunks_tmp = chunks_path.with_suffix(".json.tmp")
        chunks_tmp.write_text(
            json.dumps([c.model_dump() for c in self.chunks], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(chunks_tmp, chunks_path)

        index_path = directory / self._INDEX_FILE
        if self._index is not None and self._index.ntotal > 0:
            raw = faiss.serialize_index(self._index)
            tmp_idx = index_path.with_suffix(".faiss.tmp")
            tmp_idx.write_bytes(raw.tobytes())
            os.replace(tmp_idx, index_path)
        elif index_path.exists():
            index_path.unlink()

    @classmethod
    def load(cls, directory: Path, require_index: bool = False) -> Optional["ChapterVectorIndex"]:
        chunks_path = directory / cls._CHUNKS_FILE
        index_path = directory / cls._INDEX_FILE
        if not chunks_path.exists():
            if require_index:
                raise IndexCorruptError(f"Missing chunk metadata in {directory}.")
            return None
        try:
            raw_chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
            chunks = [ChunkRecord.model_validate(item) for item in raw_chunks]
        except (ValueError, OSError) as exc:
            raise IndexCorruptError(f"Corrupted chunk metadata in {directory}: {exc}") from exc

        if not chunks:
            if require_index:
                raise IndexCorruptError(f"Chunk metadata is empty in {directory}.")
            return cls(index=None, chunks=[])

        if not index_path.exists():
            if require_index:
                raise IndexCorruptError(f"Missing FAISS index file in {directory}.")
            return cls(index=None, chunks=chunks)

        try:
            raw_bytes = index_path.read_bytes()
            if not raw_bytes:
                raise IndexCorruptError(f"FAISS index file is empty in {directory}.")
            data = np.frombuffer(raw_bytes, dtype=np.uint8)
            index = faiss.deserialize_index(data)
        except IndexCorruptError:
            raise
        except Exception as exc:
            raise IndexCorruptError(f"Corrupted FAISS index in {directory}: {exc}") from exc

        if index.ntotal != len(chunks):
            raise IndexCorruptError(
                f"FAISS index count ({index.ntotal}) does not match chunk metadata count ({len(chunks)})."
            )
        return cls(index=index, chunks=chunks)

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 3,
        min_score: float = 0.0,
    ) -> list[tuple[ChunkRecord, float]]:
        if self.is_empty or self._index is None:
            return []
        q = np.ascontiguousarray(query_vector, dtype=np.float32).reshape(1, -1)
        if q.shape[1] != self._index.d:
            raise IndexCorruptError(
                f"Query embedding dimension ({q.shape[1]}) does not match index dimension ({self._index.d})."
            )
        if float(np.linalg.norm(q)) == 0.0:
            return []

        k = min(max(1, top_k), len(self.chunks))
        scores, indices = self._index.search(q, k)

        results: list[tuple[ChunkRecord, float]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.chunks):
                continue
            score_val = float(score)
            if score_val <= min_score:
                continue
            results.append((self.chunks[int(idx)], score_val))
        return results
