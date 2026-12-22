"""Offline tests for embeddings (local TF-IDF + mocked Gemini), FAISS indexing, and retrieval."""

import httpx
import numpy as np
import pytest

from app.textbook.config import TextbookConfig
from app.textbook.embeddings import (
    EmbeddingConfigError,
    EmbeddingModelMismatchError,
    EmbeddingServiceError,
    GeminiEmbeddingService,
    LocalTfidfEmbeddingService,
    _tokenize,
    build_embedding_service,
)
from app.textbook.index import ChapterVectorIndex, IndexCorruptError
from app.textbook.schemas import ChunkRecord


def _sample_cell_chunks() -> list[ChunkRecord]:
    return [
        ChunkRecord(
            chunk_id="cell-unit-of-life:12:p1",
            chapter_id="cell-unit-of-life",
            page=12,
            paragraph_id="p1",
            heading="8.5.1 Cell Membrane",
            text=(
                "The cell membrane is selectively permeable to some molecules present on either side of it. "
                "It regulates the transport of molecules across the plasma membrane."
            ),
        ),
        ChunkRecord(
            chunk_id="cell-unit-of-life:14:p4",
            chapter_id="cell-unit-of-life",
            page=14,
            paragraph_id="p4",
            heading="8.5.4 Mitochondria",
            text=(
                "Mitochondria are the sites of aerobic respiration. They produce cellular energy in the form "
                "of ATP, hence they are called the power houses of the cell."
            ),
        ),
        ChunkRecord(
            chunk_id="cell-unit-of-life:16:p7",
            chapter_id="cell-unit-of-life",
            page=16,
            paragraph_id="p7",
            heading="8.5.10 Nucleus",
            text=(
                "The nucleus controls cellular activities and contains chromatin material made of DNA "
                "and histone proteins."
            ),
        ),
    ]


def test_tokenize_preserves_scientific_terms():
    tokens = _tokenize("ATPase, mRNA, rRNA, tRNA, CO2, 80S, F0-F1, pH, RBC and 1.5 μm.")
    for expected in ["atpase", "mrna", "rrna", "trna", "co2", "80s", "f0-f1", "ph", "rbc", "μm"]:
        assert expected in tokens


def test_local_tfidf_faiss_index_roundtrip_and_retrieval(tmp_path):
    chunks = _sample_cell_chunks()
    embedder = LocalTfidfEmbeddingService()
    vectors = embedder.embed_documents([c.text for c in chunks])
    assert vectors.shape[0] == len(chunks)
    assert vectors.dtype == np.float32

    index = ChapterVectorIndex.build(vectors, chunks)
    index.save(tmp_path)
    embedder.save_state(tmp_path)

    loaded_index = ChapterVectorIndex.load(tmp_path, require_index=True)
    loaded_embedder = LocalTfidfEmbeddingService()
    loaded_embedder.load_state(tmp_path)
    assert loaded_index is not None

    query_vec = loaded_embedder.embed_query("Explain the function of the cell membrane")
    hits = loaded_index.search(query_vec, top_k=2)
    assert len(hits) >= 1
    top_chunk, top_score = hits[0]
    assert top_chunk.paragraph_id == "p1"
    assert top_chunk.page == 12
    assert top_score > 0.0

    # Zero-overlap query returns empty results
    empty_vec = loaded_embedder.embed_query("volcanic eruption tectonic magma")
    assert loaded_index.search(empty_vec, top_k=3) == []


def test_local_tfidf_empty_vocab_returns_zero_width_matrix():
    embedder = LocalTfidfEmbeddingService()
    vecs = embedder.embed_documents(["8", "9"])
    assert vecs.size == 0
    idx = ChapterVectorIndex.build(vecs, _sample_cell_chunks()[:2])
    assert idx.is_empty is True


def test_index_load_detects_missing_and_corrupt_faiss(tmp_path):
    chunks = _sample_cell_chunks()[:1]
    embedder = LocalTfidfEmbeddingService()
    vecs = embedder.embed_documents([chunks[0].text])
    idx = ChapterVectorIndex.build(vecs, chunks)
    idx.save(tmp_path)

    # Missing FAISS file
    faiss_path = tmp_path / "index.faiss"
    faiss_path.unlink()
    with pytest.raises(IndexCorruptError, match="Missing FAISS index"):
        ChapterVectorIndex.load(tmp_path, require_index=True)

    # Corrupted FAISS file
    faiss_path.write_bytes(b"corrupt-bytes")
    with pytest.raises(IndexCorruptError, match="Corrupted FAISS index"):
        ChapterVectorIndex.load(tmp_path, require_index=True)


def test_gemini_embedding_service_mocked_rest_calls():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == "test-key"
        if request.url.path.endswith(":batchEmbedContents"):
            return httpx.Response(
                200,
                json={
                    "embeddings": [
                        {"values": [1.0, 0.0, 0.0]},
                        {"values": [0.0, 1.0, 0.0]},
                    ]
                },
            )
        if request.url.path.endswith(":embedContent"):
            return httpx.Response(200, json={"embedding": {"values": [0.9, 0.1, 0.0]}})
        return httpx.Response(404, json={"error": "unexpected path"})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    service = GeminiEmbeddingService(api_key="test-key", model="gemini-embedding-001", client=mock_client)

    doc_vecs = service.embed_documents(["Cell membrane transport", "Mitochondria ATP"])
    assert doc_vecs.shape == (2, 3)
    assert np.isclose(np.linalg.norm(doc_vecs[0]), 1.0)

    q_vec = service.embed_query("membrane permeability")
    assert q_vec.shape == (3,)
    assert np.isclose(np.linalg.norm(q_vec), 1.0)

    index = ChapterVectorIndex.build(doc_vecs, _sample_cell_chunks()[:2])
    hits = index.search(q_vec, top_k=1)
    assert hits[0][0].paragraph_id == "p1"


def test_gemini_model_mismatch_and_malformed_responses(tmp_path):
    g1 = GeminiEmbeddingService(api_key="test-key", model="gemini-embedding-001")
    g1.save_state(tmp_path)
    g2 = GeminiEmbeddingService(api_key="test-key", model="other-model-v2")
    with pytest.raises(EmbeddingModelMismatchError, match="gemini-embedding-001"):
        g2.load_state(tmp_path)

    # HTTP 500 error
    err_client = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(500, text="server error")))
    g_err = GeminiEmbeddingService(api_key="test-key", client=err_client)
    with pytest.raises(EmbeddingServiceError, match="HTTP 500"):
        g_err.embed_query("ATP")

    # Non-JSON 200 response
    bad_json_client = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="<html>oops</html>")))
    g_bad = GeminiEmbeddingService(api_key="test-key", client=bad_json_client)
    with pytest.raises(EmbeddingServiceError, match="invalid JSON"):
        g_bad.embed_query("ATP")


def test_missing_gemini_key_raises_clear_error():
    cfg = TextbookConfig(embedding_backend="gemini", gemini_api_key="")
    with pytest.raises(EmbeddingConfigError, match="GEMINI_API_KEY"):
        build_embedding_service(cfg)


def test_auto_backend_falls_back_to_local_tfidf_without_key():
    cfg = TextbookConfig(embedding_backend="auto", gemini_api_key="")
    svc = build_embedding_service(cfg)
    assert svc.backend_name == "local_tfidf"
