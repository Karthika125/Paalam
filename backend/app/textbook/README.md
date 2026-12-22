# Textbook Processing & Retrieval Module (Developer 1)

Owns `backend/app/main.py` and `backend/app/textbook/` (`/api/textbook/*`).

## Pipeline

```text
Textbook Page Upload (Image / text-based PDF)
  -> Validation & local storage (backend/data/uploads/)
  -> OCR (RapidOCR ONNX by default, optional Tesseract) / PDF text extraction
  -> Text cleaning & soft-hyphen repair
  -> Heading & paragraph segmentation (stable paragraph_id values)
  -> Chunking with page/chapter/paragraph metadata
  -> Embeddings (Gemini gemini-embedding-001 if GEMINI_API_KEY set; local TF-IDF fallback otherwise)
  -> FAISS vector index (IndexFlatIP over L2-normalized vectors)
  -> Semantic/vector retrieval with exact source references
```

## Storage layout (`backend/data/`, gitignored)

- `uploads/<chapter_id>/page_001_<filename>` — uploaded textbook page images or PDFs
- `chapters/<chapter_id>.json` — chapter metadata, per-page OCR text, extracted paragraphs, chunks, warnings
- `indexes/<chapter_id>/index.faiss` — persisted FAISS vector index
- `indexes/<chapter_id>/chunks.json` — chunk metadata aligned with FAISS row indices
- `indexes/<chapter_id>/embedding_state.json` — embedding backend metadata (and TF-IDF vocabulary/IDF when using `local_tfidf`)

All uploaded and processed content persists across backend restarts.

## OCR Backend

- **Default: `rapidocr`** (`rapidocr-onnxruntime`) — lightweight PP-OCR ONNX models via CPU, **no external system binary required**, works out of the box on Windows Python 3.11. Bounding boxes are grouped into lines and paragraph breaks.
- **Optional: `tesseract`** — set `TEXTBOOK_OCR_BACKEND=tesseract` (and `TESSERACT_CMD` if not on `PATH`).

OCR sits behind the `OCRService` protocol in `ocr.py` so it can be swapped without changing processing or API code.

## Embedding Backend & Fallback

- **Preferred: `gemini`** — REST calls to `gemini-embedding-001` (`:batchEmbedContents` / `:embedContent`) using `GEMINI_API_KEY` read from environment variables only (passed via `x-goog-api-key` header).
- **Fallback: `local_tfidf`** — used automatically when `TEXTBOOK_EMBEDDING_BACKEND=auto` and `GEMINI_API_KEY` is not set (or explicitly with `TEXTBOOK_EMBEDDING_BACKEND=local_tfidf`). Builds L2-normalized word/bigram TF-IDF vectors stored alongside the FAISS index.

> **Important:** `local_tfidf` is a lexical fallback intended to keep the prototype runnable and testable offline without API keys. It does **not** provide dense semantic similarity equivalent to the Gemini Embedding API (for example, synonyms without shared words will not match).

## Integration Notes

### For Ashwin (Developer 2 — AI Learning Engine)
- Mount your router in `backend/app/main.py` (integration point is commented there):
  ```python
  from app.learning.router import router as learning_router
  app.include_router(learning_router)
  ```
- **Field mapping:** `POST /api/textbook/retrieve` returns `data.content`. Your `POST /api/learning/explain` contract expects `textbook_context`. The integration layer should map `data.content -> textbook_context` and pass `data.sources` through unchanged (`{page, paragraph_id, text}`).
- Every backend response uses the shared `{success, data, error}` envelope.

### For Rio (Developer 3 — Frontend)
- CORS origins default to `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, `http://127.0.0.1:3000` (configurable via `CORS_ALLOW_ORIGINS`).
- Endpoints:
  - `GET /api/health`
  - `POST /api/textbook/upload` (multipart/form-data: `file`, optional `chapter_id`, `chapter_title`, `page`)
  - `POST /api/textbook/process` (`{"chapter_id": "..."}`)
  - `POST /api/textbook/retrieve` (`{"chapter_id": "...", "query": "...", "top_k": 3}`)
  - `GET /api/textbook/{chapter_id}`
- Swagger docs: `http://localhost:8000/docs`

## Run & Test

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload
.\.venv\Scripts\pytest.exe
```
