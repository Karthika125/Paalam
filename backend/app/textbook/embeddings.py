"""Embedding generation services (Gemini API + clearly labeled local fallback)."""

from collections import Counter
import json
import math
import os
from pathlib import Path
import re
from typing import Optional, Protocol

import httpx
import numpy as np

from .config import TextbookConfig

# Keep meaningful scientific tokens such as ATP, DNA, RNA, CO2, 80S, F0-F1, pH, mRNA, μm
_TOKEN_RE = re.compile(r"[a-z0-9μ]+(?:-[a-z0-9]+)?")
_STOPWORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "of", "to", "in", "on", "at", "by", "for", "with", "from", "as",
        "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
        "it", "its", "they", "them", "their", "we", "our", "you", "your",
        "what", "which", "who", "whom", "how", "why", "when", "where",
        "explain", "describe", "define", "tell", "me", "about", "does", "do", "did",
        "can", "could", "will", "would", "shall", "should", "may", "might", "also",
    }
)
# Preserve uppercase/mixed-case short scientific abbreviations even if length == 2
_SHORT_KEEP = frozenset({"ph", "co2", "o2", "n2", "h2", "atp", "adp", "dna", "rna", "rbc", "80s", "70s", "μm"})


class EmbeddingConfigError(RuntimeError):
    """Raised when a requested embedding backend is missing configuration."""


class EmbeddingServiceError(RuntimeError):
    """Raised when embedding generation fails."""


class EmbeddingModelMismatchError(EmbeddingServiceError):
    """Raised when the configured embedding model does not match the persisted chapter index."""


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _l2_normalize_rows(matrix: np.ndarray) -> np.ndarray:
    arr = np.asarray(matrix, dtype=np.float32)
    if arr.ndim == 1:
        norm = float(np.linalg.norm(arr))
        return arr / norm if norm > 0 else arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms > 0, norms, 1.0)
    return (arr / safe_norms).astype(np.float32)


def _tokenize(text: str) -> list[str]:
    """Tokenize into lowercased content words, scientific tokens, and adjacent bigrams."""
    candidates = _TOKEN_RE.findall(text.lower())
    raw = [t for t in candidates if (t in _SHORT_KEEP or (t not in _STOPWORDS and len(t) > 1))]
    if not raw:
        raw = [t for t in candidates if len(t) > 1]
    # Lightweight singularization so "membranes" matches "membrane" (skip acronyms/codes with digits)
    stems = [
        t[:-1]
        if len(t) > 4 and t.isalpha() and t.endswith("s") and not t.endswith("ss")
        else t
        for t in raw
    ]
    tokens = list(stems)
    for i in range(len(stems) - 1):
        tokens.append(f"{stems[i]}_{stems[i + 1]}")
    return tokens


class EmbeddingService(Protocol):
    """Minimal interface keeping embedding generation separate from retrieval."""

    backend_name: str

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        ...

    def embed_query(self, text: str) -> np.ndarray:
        ...

    def save_state(self, directory: Path) -> None:
        ...

    def load_state(self, directory: Path) -> None:
        ...


class GeminiEmbeddingService:
    """Preferred dense semantic embedding backend using the Gemini REST API."""

    backend_name = "gemini"
    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
    _STATE_FILE = "embedding_state.json"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-embedding-001",
        timeout: float = 30.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        if not api_key:
            raise EmbeddingConfigError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY or use TEXTBOOK_EMBEDDING_BACKEND=local_tfidf."
            )
        self.api_key = api_key
        self.model = model.removeprefix("models/")
        self.timeout = timeout
        self._client = client

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }

    def _post(self, url: str, payload: dict) -> dict:
        try:
            if self._client is not None:
                resp = self._client.post(url, headers=self._headers(), json=payload, timeout=self.timeout)
            else:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(url, headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            raise EmbeddingServiceError(f"Gemini embedding request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise EmbeddingServiceError(
                f"Gemini embedding API returned HTTP {resp.status_code}: {resp.text[:240]}"
            )
        try:
            data = resp.json()
        except ValueError as exc:
            raise EmbeddingServiceError("Gemini embedding API returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise EmbeddingServiceError("Gemini embedding API returned an unexpected payload.")
        return data

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)

        model_ref = f"models/{self.model}"
        url = f"{self._BASE_URL}/{model_ref}:batchEmbedContents"
        all_vectors: list[list[float]] = []

        batch_size = 50
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            payload = {
                "requests": [
                    {
                        "model": model_ref,
                        "content": {"parts": [{"text": text}]},
                        "taskType": "RETRIEVAL_DOCUMENT",
                    }
                    for text in batch
                ]
            }
            data = self._post(url, payload)
            embeddings = data.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                raise EmbeddingServiceError("Unexpected Gemini batchEmbedContents response format.")
            for item in embeddings:
                values = item.get("values") if isinstance(item, dict) else None
                if not isinstance(values, list) or not values:
                    raise EmbeddingServiceError("Gemini embedding response missing vector values.")
                all_vectors.append(values)

        return _l2_normalize_rows(np.array(all_vectors, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        model_ref = f"models/{self.model}"
        url = f"{self._BASE_URL}/{model_ref}:embedContent"
        payload = {
            "model": model_ref,
            "content": {"parts": [{"text": text}]},
            "taskType": "RETRIEVAL_QUERY",
        }
        data = self._post(url, payload)
        embedding = data.get("embedding")
        values = embedding.get("values") if isinstance(embedding, dict) else None
        if not isinstance(values, list) or not values:
            raise EmbeddingServiceError("Gemini embedContent response missing vector values.")
        return _l2_normalize_rows(np.array(values, dtype=np.float32))

    def save_state(self, directory: Path) -> None:
        meta = {"backend": self.backend_name, "model": self.model}
        _atomic_write_json(directory / self._STATE_FILE, meta)

    def load_state(self, directory: Path) -> None:
        path = directory / self._STATE_FILE
        if not path.exists():
            raise EmbeddingServiceError(f"Missing Gemini embedding metadata in {directory}.")
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise EmbeddingServiceError(f"Corrupted embedding metadata in {directory}.") from exc
        stored_model = str(meta.get("model", "")).removeprefix("models/").strip()
        if stored_model and stored_model != self.model:
            raise EmbeddingModelMismatchError(
                f"Chapter index was built with Gemini model '{stored_model}', "
                f"but GEMINI_EMBEDDING_MODEL is '{self.model}'. "
                "Restore the matching model or reprocess the chapter."
            )


class LocalTfidfEmbeddingService:
    """Offline lexical TF-IDF fallback embedder (no API key required).

    NOTE: This fallback uses term/bigram overlap with smoothed IDF weighting.
    It does NOT provide semantic quality equivalent to dense neural embeddings
    such as Gemini Embedding API.
    """

    backend_name = "local_tfidf"
    _STATE_FILE = "embedding_state.json"

    def __init__(self) -> None:
        self._vocab: dict[str, int] = {}
        self._idf: np.ndarray = np.zeros(0, dtype=np.float32)

    def _vectorize(self, texts: list[str]) -> np.ndarray:
        if not self._vocab:
            return np.zeros((len(texts), 0), dtype=np.float32)
        matrix = np.zeros((len(texts), len(self._vocab)), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            counts = Counter(_tokenize(text))
            for token, count in counts.items():
                col = self._vocab.get(token)
                if col is not None:
                    tf = 1.0 + math.log(count)
                    matrix[row_idx, col] = tf * self._idf[col]
        return _l2_normalize_rows(matrix)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            self._vocab = {}
            self._idf = np.zeros(0, dtype=np.float32)
            return np.zeros((0, 0), dtype=np.float32)

        doc_tokens = [_tokenize(text) for text in texts]
        df: Counter[str] = Counter()
        for tokens in doc_tokens:
            df.update(set(tokens))

        vocab_terms = sorted(df.keys())
        if not vocab_terms:
            self._vocab = {}
            self._idf = np.zeros(0, dtype=np.float32)
            return np.zeros((len(texts), 0), dtype=np.float32)

        self._vocab = {term: idx for idx, term in enumerate(vocab_terms)}
        num_docs = len(texts)
        self._idf = np.array(
            [math.log((1.0 + num_docs) / (1.0 + df[term])) + 1.0 for term in vocab_terms],
            dtype=np.float32,
        )
        return self._vectorize(texts)

    def embed_query(self, text: str) -> np.ndarray:
        vec = self._vectorize([text])
        if vec.shape[1] == 0:
            return np.zeros(0, dtype=np.float32)
        return vec[0]

    def save_state(self, directory: Path) -> None:
        state = {
            "backend": self.backend_name,
            "vocab": self._vocab,
            "idf": self._idf.tolist(),
        }
        _atomic_write_json(directory / self._STATE_FILE, state)

    def load_state(self, directory: Path) -> None:
        path = directory / self._STATE_FILE
        if not path.exists():
            raise EmbeddingServiceError(f"Missing local embedding state in {directory}.")
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise EmbeddingServiceError(f"Corrupted local embedding state in {directory}.") from exc
        self._vocab = {str(k): int(v) for k, v in state.get("vocab", {}).items()}
        self._idf = np.array(state.get("idf", []), dtype=np.float32)


def build_embedding_service(
    config: TextbookConfig,
    backend_override: Optional[str] = None,
) -> EmbeddingService:
    """Instantiate the configured embedding backend."""
    backend = (backend_override or config.embedding_backend or "auto").strip().lower()

    if backend == "gemini":
        return GeminiEmbeddingService(
            api_key=config.gemini_api_key,
            model=config.gemini_embedding_model,
        )
    if backend == "local_tfidf":
        return LocalTfidfEmbeddingService()
    if backend == "auto":
        if config.gemini_api_key:
            return GeminiEmbeddingService(
                api_key=config.gemini_api_key,
                model=config.gemini_embedding_model,
            )
        return LocalTfidfEmbeddingService()

    raise EmbeddingConfigError(
        f"Unsupported embedding backend '{backend}'. Choose 'auto', 'gemini', or 'local_tfidf'."
    )
