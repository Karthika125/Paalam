"""High-level orchestration for textbook upload, OCR processing, indexing, and retrieval."""

from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
import re
import threading
from typing import Optional

from PIL import Image, UnidentifiedImageError
import numpy as np

from .config import TextbookConfig
from .embeddings import (
    EmbeddingConfigError,
    EmbeddingModelMismatchError,
    EmbeddingService,
    EmbeddingServiceError,
    build_embedding_service,
)
from .index import ChapterVectorIndex, IndexCorruptError
from .ocr import OCRError, OCRService, build_ocr_service, extract_pdf_pages
from .processing import is_running_header_or_page_number, segment_page_text
from .schemas import (
    ChapterInfoData,
    ChapterRecord,
    ChunkRecord,
    PageSummary,
    ParagraphRecord,
    ProcessResponseData,
    RetrieveResponseData,
    SourceRef,
    UploadedPageRecord,
    UploadResponseData,
)
from .storage import (
    ChapterStore,
    generate_chapter_id,
    sanitize_filename,
    utc_now_iso,
    validate_chapter_id,
)

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
ALLOWED_PDF_EXTENSIONS = {".pdf"}
ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_PDF_EXTENSIONS
# Upper bound on image size (phone cameras go up to about 50 MP). Larger images are rejected
# with 400 before any decoding, instead of failing later as a server error.
MAX_IMAGE_PIXELS = 60_000_000

_QUERY_PREFIX_RE = re.compile(
    r"^(?:explain|describe|define|what is|what are|tell me about|how does|how do|why is|why are|give)\s+(?:the\s+)?(?:function(?:s)?\s+of\s+(?:the\s+)?)?",
    re.IGNORECASE,
)
_WORD_SET_RE = re.compile(r"[a-z0-9]+")


class TextbookServiceError(Exception):
    """Domain error carrying an HTTP status code and user-friendly message."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _token_jaccard(text_a: str, text_b: str) -> float:
    set_a = set(_WORD_SET_RE.findall(text_a.lower()))
    set_b = set(_WORD_SET_RE.findall(text_b.lower()))
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def _infer_topic(
    query: str,
    matched_chunks: list[ChunkRecord],
    chapter_title: Optional[str] = None,
) -> str:
    for chunk in matched_chunks:
        if chunk.heading and chunk.heading.strip():
            raw_heading = chunk.heading.strip()
            # Never surface a running chapter banner or printed page number as section topic
            if is_running_header_or_page_number(raw_heading, chapter_title=chapter_title, block_index=0, total_blocks=1):
                continue
            heading = re.sub(r"^\d+(?:\.\d+)*\s+", "", raw_heading).strip()
            if heading:
                return heading
    cleaned = _QUERY_PREFIX_RE.sub("", query.strip()).rstrip("?.! ")
    if not cleaned:
        cleaned = query.strip().rstrip("?.! ")
    return cleaned.title() if len(cleaned) <= 60 else cleaned[:60].strip().title()


def _validate_upload_bytes(filename: str, data: bytes, max_bytes: int) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise TextbookServiceError(
            400,
            f"Unsupported file type '{ext or 'unknown'}'. Allowed types: {allowed}.",
        )
    if not data:
        raise TextbookServiceError(400, "Uploaded file is empty.")
    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise TextbookServiceError(
            413,
            f"Uploaded file exceeds the maximum allowed size of {max_mb} MB.",
        )

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        try:
            with Image.open(BytesIO(data)) as img:
                width, height = img.size
                if width * height > MAX_IMAGE_PIXELS:
                    raise TextbookServiceError(
                        400,
                        f"Image '{filename}' is too large ({width}x{height}). "
                        f"Use a photo under {MAX_IMAGE_PIXELS // 1_000_000} megapixels.",
                    )
                img.verify()
        except Image.DecompressionBombError as exc:
            raise TextbookServiceError(400, f"Image '{filename}' has too many pixels to process safely.") from exc
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise TextbookServiceError(
                400,
                f"Uploaded file '{filename}' is not a valid image: {exc}",
            ) from exc
        return "image"

    if not data.startswith(b"%PDF-"):
        raise TextbookServiceError(
            400,
            f"Uploaded file '{filename}' is not a valid PDF document.",
        )
    return "pdf"


def _count_pdf_pages(data: bytes, filename: str) -> int:
    """Pages in a PDF, so upload can reserve its page range. A PDF whose pages cannot be
    counted is rejected, because guessing would make later page numbers collide."""
    try:
        from pypdf import PdfReader

        count = len(PdfReader(BytesIO(data)).pages)
    except Exception as exc:  # noqa: BLE001 - any parse failure means the PDF is unusable
        raise TextbookServiceError(400, f"Could not read the pages of PDF '{filename}'.") from exc
    if count < 1:
        raise TextbookServiceError(400, f"PDF '{filename}' has no pages.")
    return count


def _last_page(entry: UploadedPageRecord) -> int:
    return entry.page + max(entry.page_count, 1) - 1


# Reads and writes of a chapter record are serialised, and processing merges in pages that
# were uploaded while it ran, so none are lost. These are in-process locks: they protect a
# single server process (one uvicorn worker), which is how the prototype is run.
_CHAPTER_LOCKS: dict[str, threading.Lock] = {}
_CHAPTER_LOCKS_GUARD = threading.Lock()


_PROCESSING_LOCKS: dict[str, threading.Lock] = {}


@contextmanager
def _chapter_lock(chapter_id: str):
    """Short lock around reading and writing one chapter's record."""
    with _CHAPTER_LOCKS_GUARD:
        lock = _CHAPTER_LOCKS.setdefault(chapter_id, threading.Lock())
    with lock:
        yield


def _processing_lock(chapter_id: str) -> threading.Lock:
    """Lock that allows only one processing run per chapter at a time."""
    with _CHAPTER_LOCKS_GUARD:
        return _PROCESSING_LOCKS.setdefault(chapter_id, threading.Lock())


class TextbookService:
    """Coordinates upload, OCR, cleaning, chunking, embedding, indexing, and retrieval."""

    def __init__(
        self,
        config: TextbookConfig,
        ocr_service: Optional[OCRService] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ) -> None:
        self.config = config
        self.store = ChapterStore(config)
        self._ocr_service = ocr_service
        self._embedding_service = embedding_service

    def _get_ocr_service(self) -> OCRService:
        if self._ocr_service is not None:
            return self._ocr_service
        try:
            self._ocr_service = build_ocr_service(self.config)
            return self._ocr_service
        except OCRError as exc:
            raise TextbookServiceError(500, str(exc)) from exc

    def _get_embedding_service(self, backend_override: Optional[str] = None) -> EmbeddingService:
        if self._embedding_service is not None:
            return self._embedding_service
        try:
            return build_embedding_service(self.config, backend_override=backend_override)
        except EmbeddingConfigError as exc:
            raise TextbookServiceError(503, str(exc)) from exc

    def _require_chapter(self, chapter_id: str) -> ChapterRecord:
        try:
            safe_id = validate_chapter_id(chapter_id)
        except ValueError as exc:
            raise TextbookServiceError(400, str(exc)) from exc
        record = self.store.load_chapter(safe_id)
        if record is None:
            raise TextbookServiceError(404, f"Chapter '{safe_id}' not found.")
        return record

    def upload_page(
        self,
        filename: str,
        content_type: str,
        data: bytes,
        chapter_id: Optional[str] = None,
        chapter_title: Optional[str] = None,
        page: Optional[int] = None,
    ) -> UploadResponseData:
        safe_filename = sanitize_filename(filename or "page")
        file_kind = _validate_upload_bytes(safe_filename, data, self.config.max_upload_bytes)

        if page is not None and page < 1:
            raise TextbookServiceError(400, "Page number must be a positive integer (1 or greater).")

        now = utc_now_iso()
        clean_title = chapter_title.strip() if chapter_title and chapter_title.strip() else None
        # Ignore Swagger placeholder literal "string" if passed unintentionally
        if clean_title and clean_title.lower() == "string":
            clean_title = None

        if chapter_id and chapter_id.strip():
            try:
                resolved_id = validate_chapter_id(chapter_id)
            except ValueError as exc:
                raise TextbookServiceError(400, str(exc)) from exc
            is_new_id = False
        else:
            resolved_id = generate_chapter_id(clean_title or safe_filename)
            is_new_id = True

        page_count = _count_pdf_pages(data, safe_filename) if file_kind == "pdf" else 1

        with _chapter_lock(resolved_id):
            return self._store_upload(
                resolved_id=resolved_id,
                is_new_id=is_new_id,
                clean_title=clean_title,
                safe_filename=safe_filename,
                content_type=content_type,
                data=data,
                file_kind=file_kind,
                page=page,
                page_count=page_count,
                now=now,
            )

    def _backfill_pdf_page_counts(self, record: ChapterRecord) -> None:
        """Chapters saved before page_count existed have it defaulted to 1. Count those PDFs
        from the stored file so page ranges and overlap checks are right for them too."""
        for entry in record.pages:
            if entry.file_kind != "pdf" or "page_count" in entry.model_fields_set:
                continue
            path = self.config.data_dir / entry.stored_path
            try:
                entry.page_count = _count_pdf_pages(path.read_bytes(), entry.filename)
            except (OSError, TextbookServiceError):
                continue  # unreadable legacy file: keep 1; processing reports the problem

    def _store_upload(
        self,
        *,
        resolved_id: str,
        is_new_id: bool,
        clean_title: Optional[str],
        safe_filename: str,
        content_type: str,
        data: bytes,
        file_kind: str,
        page: Optional[int],
        page_count: int,
        now: str,
    ) -> UploadResponseData:
        record = None if is_new_id else self.store.load_chapter(resolved_id)
        if record is None:
            record = ChapterRecord(
                chapter_id=resolved_id,
                title=clean_title,
                status="uploaded",
                created_at=now,
                updated_at=now,
            )

        if clean_title and not record.title:
            record.title = clean_title

        self._backfill_pdf_page_counts(record)

        if page is not None:
            page_num = page
            page_source = "user_provided"
            # Re-uploading the same start page replaces it; any other overlap would make two
            # different passages cite the same page number.
            new_last = page_num + page_count - 1
            for existing in record.pages:
                if existing.page == page_num:
                    continue
                if existing.page <= new_last and page_num <= _last_page(existing):
                    raise TextbookServiceError(
                        409,
                        f"Pages {page_num}-{new_last} overlap pages {existing.page}-{_last_page(existing)} "
                        f"already uploaded ('{existing.filename}'). Choose a different page number.",
                    )
        else:
            page_num = max((_last_page(p) for p in record.pages), default=0) + 1
            page_source = "pdf_page" if file_kind == "pdf" else "upload_sequence"

        dest = self.store.save_upload(resolved_id, page_num, safe_filename, data)
        rel_path = str(dest.relative_to(self.config.data_dir))

        page_entry = UploadedPageRecord(
            page=page_num,
            page_count=page_count,
            page_source=page_source,
            filename=safe_filename,
            stored_path=rel_path,
            content_type=content_type or ("application/pdf" if file_kind == "pdf" else "image/png"),
            size_bytes=len(data),
            file_kind=file_kind,
            ocr_status="pending",
        )

        # Clean up previous stored file if re-uploading same page number with a different filename
        for existing in record.pages:
            if existing.page == page_num and existing.stored_path != rel_path:
                old_file = self.config.data_dir / existing.stored_path
                if old_file.exists():
                    try:
                        old_file.unlink()
                    except OSError:
                        pass

        record.pages = [p for p in record.pages if p.page != page_num]
        record.pages.append(page_entry)
        record.pages.sort(key=lambda p: p.page)
        record.status = "uploaded"
        record.updated_at = now

        self.store.save_chapter(record)

        return UploadResponseData(
            chapter_id=record.chapter_id,
            title=record.title,
            page=page_num,
            page_source=page_source,
            filename=safe_filename,
            file_kind=file_kind,
            size_bytes=len(data),
            status=record.status,
            total_pages=len(record.pages),
        )

    def _clear_index(self, index_dir: Path) -> None:
        empty_index = ChapterVectorIndex.build(vectors=np.zeros((0, 0), dtype=np.float32), chunks=[])
        empty_index.save(index_dir)
        state_path = index_dir / "embedding_state.json"
        if state_path.exists():
            try:
                state_path.unlink()
            except OSError:
                pass

    def process_chapter(self, chapter_id: str) -> ProcessResponseData:
        try:
            safe_id = validate_chapter_id(chapter_id)
        except ValueError as exc:
            raise TextbookServiceError(400, str(exc)) from exc
        # Only one processing run per chapter at a time. Uploads are NOT blocked while OCR and
        # embedding run; pages uploaded meanwhile are merged in when the result is saved.
        processing = _processing_lock(safe_id)
        if not processing.acquire(blocking=False):
            raise TextbookServiceError(409, f"Chapter '{safe_id}' is already being processed. Try again shortly.")
        try:
            return self._process_locked(safe_id)
        finally:
            processing.release()

    def _save_processed(self, record: ChapterRecord, snapshot: set[tuple[int, str, int]]) -> str:
        """Save a processing result without losing pages uploaded while it ran.

        Returns the saved status: "uploaded" when new pages arrived, meaning the chapter
        must be processed again to include them."""
        with _chapter_lock(record.chapter_id):
            current = self.store.load_chapter(record.chapter_id)
            new_pages = [] if current is None else [
                p for p in current.pages if (p.page, p.stored_path, p.size_bytes) not in snapshot
            ]
            if new_pages:
                replaced = {p.page for p in new_pages}
                record.pages = [p for p in record.pages if p.page not in replaced] + new_pages
                record.pages.sort(key=lambda p: p.page)
                record.status = "uploaded"
                record.warnings.append(
                    f"{len(new_pages)} page(s) were uploaded during processing. "
                    "Process the chapter again to include them."
                )
            if current is not None and current.title and not record.title:
                record.title = current.title
            self.store.save_chapter(record)
            return record.status

    def _process_locked(self, chapter_id: str) -> ProcessResponseData:
        record = self._require_chapter(chapter_id)
        if not record.pages:
            raise TextbookServiceError(400, f"Chapter '{record.chapter_id}' has no uploaded pages.")
        snapshot = {(p.page, p.stored_path, p.size_bytes) for p in record.pages}

        ocr_service: Optional[OCRService] = None
        used_backends: set[str] = set()
        warnings: list[str] = []
        all_paragraphs: list[ParagraphRecord] = []
        all_chunks: list[ChunkRecord] = []
        para_idx = 1
        pages_processed = 0
        pages_empty = 0
        pages_failed = 0
        current_heading: Optional[str] = None
        used_page_numbers: set[int] = set()
        sorted_pages = sorted(record.pages, key=lambda p: p.page)

        for page_entry in sorted_pages:
            file_path = self.config.data_dir / page_entry.stored_path
            if not file_path.exists():
                page_entry.ocr_status = "failed"
                page_entry.error = f"Stored file missing for page {page_entry.page}."
                page_entry.raw_text = ""
                page_entry.cleaned_text = ""
                page_entry.paragraph_count = 0
                warnings.append(page_entry.error)
                pages_failed += 1
                continue

            if page_entry.file_kind == "pdf":
                try:
                    pdf_pages = extract_pdf_pages(file_path)
                    used_backends.add("pypdf")
                except OCRError as exc:
                    page_entry.ocr_status = "failed"
                    page_entry.error = str(exc)
                    page_entry.raw_text = ""
                    page_entry.cleaned_text = ""
                    page_entry.paragraph_count = 0
                    warnings.append(f"PDF extraction failed for page {page_entry.page}: {exc}")
                    pages_failed += 1
                    continue

                page_raw_parts: list[str] = []
                page_cleaned_parts: list[str] = []
                page_para_count = 0
                start_page = page_entry.page
                if start_page in used_page_numbers:
                    start_page = max(used_page_numbers) + 1

                for offset, (_pdf_page_num, raw_text) in enumerate(pdf_pages):
                    effective_page = start_page + offset
                    while effective_page in used_page_numbers:
                        effective_page += 1
                    used_page_numbers.add(effective_page)

                    cleaned, paras, chunks, para_idx, current_heading = segment_page_text(
                        chapter_id=record.chapter_id,
                        page=effective_page,
                        raw_text=raw_text,
                        start_paragraph_index=para_idx,
                        max_chunk_chars=self.config.chunk_max_chars,
                        overlap_chars=self.config.chunk_overlap_chars,
                        initial_heading=current_heading,
                        chapter_title=record.title,
                    )
                    if raw_text.strip():
                        page_raw_parts.append(raw_text)
                    if cleaned:
                        page_cleaned_parts.append(cleaned)
                    all_paragraphs.extend(paras)
                    all_chunks.extend(chunks)
                    page_para_count += len(paras)

                # Record the real page count so later uploads number around the whole PDF.
                page_entry.page_count = max(len(pdf_pages), 1)
                page_entry.raw_text = "\n\n".join(page_raw_parts)
                page_entry.cleaned_text = "\n\n".join(page_cleaned_parts)
                page_entry.paragraph_count = page_para_count
                if page_para_count == 0:
                    page_entry.ocr_status = "empty"
                    page_entry.error = None
                    pages_empty += 1
                    warnings.append(
                        f"No extractable text found in PDF '{page_entry.filename}' (scanned PDFs should be uploaded as images)."
                    )
                else:
                    page_entry.ocr_status = "ok"
                    page_entry.error = None
                    pages_processed += 1
                continue

            # Image OCR path
            if ocr_service is None:
                ocr_service = self._get_ocr_service()
            try:
                result = ocr_service.extract(file_path)
                used_backends.add(result.backend)
            except OCRError as exc:
                page_entry.ocr_status = "failed"
                page_entry.error = str(exc)
                page_entry.raw_text = ""
                page_entry.cleaned_text = ""
                page_entry.paragraph_count = 0
                warnings.append(f"OCR failed for page {page_entry.page}: {exc}")
                pages_failed += 1
                continue

            effective_page = page_entry.page
            if effective_page in used_page_numbers and page_entry.page_source == "upload_sequence":
                effective_page = max(used_page_numbers) + 1
            used_page_numbers.add(effective_page)

            cleaned, paras, chunks, para_idx, current_heading = segment_page_text(
                chapter_id=record.chapter_id,
                page=effective_page,
                raw_text=result.text,
                start_paragraph_index=para_idx,
                max_chunk_chars=self.config.chunk_max_chars,
                overlap_chars=self.config.chunk_overlap_chars,
                initial_heading=current_heading,
                chapter_title=record.title,
            )
            page_entry.raw_text = result.text
            page_entry.cleaned_text = cleaned
            page_entry.paragraph_count = len(paras)
            if not paras:
                page_entry.ocr_status = "empty"
                page_entry.error = None
                pages_empty += 1
                warnings.append(
                    result.warning
                    or f"No readable text extracted from page {effective_page} ({page_entry.filename})."
                )
            else:
                page_entry.ocr_status = "ok"
                page_entry.error = None
                pages_processed += 1
                all_paragraphs.extend(paras)
                all_chunks.extend(chunks)

        # Ensure a trailing heading with no following body paragraph anywhere in the chapter stays searchable
        if current_heading and not any(c.heading == current_heading for c in all_chunks):
            for para in reversed(all_paragraphs):
                if para.block_type == "heading" and para.text == current_heading:
                    all_chunks.append(
                        ChunkRecord(
                            chunk_id=f"{record.chapter_id}:{para.page}:{para.paragraph_id}",
                            chapter_id=record.chapter_id,
                            page=para.page,
                            paragraph_id=para.paragraph_id,
                            heading=para.heading,
                            block_type="heading",
                            text=para.text,
                        )
                    )
                    break

        ocr_backend_label = ",".join(sorted(used_backends)) if used_backends else self.config.ocr_backend
        record.paragraphs = all_paragraphs
        record.chunks = all_chunks
        record.ocr_backend = ocr_backend_label
        record.warnings = warnings
        record.updated_at = utc_now_iso()

        index_dir = self.store.index_dir(record.chapter_id)
        if not all_chunks:
            self._clear_index(index_dir)
            record.status = "empty" if pages_failed == 0 or pages_empty > 0 else "failed"
            record.embedding_backend = None
            saved_status = self._save_processed(record, snapshot)
            return ProcessResponseData(
                chapter_id=record.chapter_id,
                status=saved_status,
                pages_processed=pages_processed,
                pages_empty=pages_empty,
                pages_failed=pages_failed,
                paragraphs_extracted=len(all_paragraphs),
                chunks_indexed=0,
                ocr_backend=ocr_backend_label,
                embedding_backend=None,
                warnings=warnings,
            )

        embedder = self._get_embedding_service()
        embed_texts = [
            f"{chunk.heading}\n{chunk.text}"
            if chunk.heading and chunk.heading != chunk.text and chunk.block_type != "figure_caption"
            else chunk.text
            for chunk in all_chunks
        ]
        try:
            vectors = embedder.embed_documents(embed_texts)
        except EmbeddingServiceError as exc:
            raise TextbookServiceError(502, str(exc)) from exc

        index = ChapterVectorIndex.build(vectors, all_chunks)
        if index.is_empty:
            self._clear_index(index_dir)
            warnings.append(
                "Extracted text contained no usable indexable terms under the selected embedding backend."
            )
            record.warnings = warnings
            record.status = "empty"
            record.embedding_backend = None
            saved_status = self._save_processed(record, snapshot)
            return ProcessResponseData(
                chapter_id=record.chapter_id,
                status=saved_status,
                pages_processed=pages_processed,
                pages_empty=pages_empty,
                pages_failed=pages_failed,
                paragraphs_extracted=len(all_paragraphs),
                chunks_indexed=0,
                ocr_backend=ocr_backend_label,
                embedding_backend=None,
                warnings=warnings,
            )

        # Persist embedding metadata before index and chapter record for safer recovery
        embedder.save_state(index_dir)
        index.save(index_dir)

        record.status = "processed"
        record.embedding_backend = embedder.backend_name
        saved_status = self._save_processed(record, snapshot)

        return ProcessResponseData(
            chapter_id=record.chapter_id,
            status=saved_status,
            pages_processed=pages_processed,
            pages_empty=pages_empty,
            pages_failed=pages_failed,
            paragraphs_extracted=len(all_paragraphs),
            chunks_indexed=len(all_chunks),
            ocr_backend=ocr_backend_label,
            embedding_backend=embedder.backend_name,
            warnings=warnings,
        )

    def retrieve(self, chapter_id: str, query: str, top_k: int = 3) -> RetrieveResponseData:
        record = self._require_chapter(chapter_id)
        clean_query = query.strip()
        if not clean_query:
            raise TextbookServiceError(400, "Query must not be empty.")

        if record.status == "uploaded":
            raise TextbookServiceError(
                400,
                f"Chapter '{record.chapter_id}' has not been processed yet. Call POST /api/textbook/process first.",
            )

        if record.status != "processed" or not record.chunks:
            return RetrieveResponseData(
                chapter_id=record.chapter_id,
                topic=_infer_topic(clean_query, [], chapter_title=record.title),
                content="",
                sources=[],
                embedding_backend=record.embedding_backend,
            )

        index_dir = self.store.index_dir(record.chapter_id)
        try:
            index = ChapterVectorIndex.load(index_dir, require_index=True)
        except IndexCorruptError as exc:
            raise TextbookServiceError(
                409,
                f"Vector index for chapter '{record.chapter_id}' is missing or corrupted. "
                f"Please reprocess the chapter. ({exc})",
            ) from exc

        if index is None or index.is_empty:
            raise TextbookServiceError(
                409,
                f"Vector index for chapter '{record.chapter_id}' is missing or empty. "
                "Please reprocess the chapter.",
            )

        embedder = self._get_embedding_service(backend_override=record.embedding_backend)
        try:
            embedder.load_state(index_dir)
            query_vec = embedder.embed_query(clean_query)
        except EmbeddingModelMismatchError as exc:
            raise TextbookServiceError(409, str(exc)) from exc
        except EmbeddingServiceError as exc:
            raise TextbookServiceError(502, str(exc)) from exc

        min_score = self.config.gemini_min_score if embedder.backend_name == "gemini" else 0.0
        candidate_k = min(max(top_k * 2, top_k), len(index.chunks))
        try:
            hits = index.search(query_vec, top_k=candidate_k, min_score=min_score)
        except IndexCorruptError as exc:
            raise TextbookServiceError(
                409,
                f"Vector index for chapter '{record.chapter_id}' is incompatible with the query embedding. "
                f"Please reprocess the chapter. ({exc})",
            ) from exc

        if not hits:
            return RetrieveResponseData(
                chapter_id=record.chapter_id,
                topic=_infer_topic(clean_query, [], chapter_title=record.title),
                content="",
                sources=[],
                embedding_backend=embedder.backend_name,
            )

        matched_chunks: list[ChunkRecord] = []
        sources: list[SourceRef] = []
        seen_exact: set[tuple[int, str, str]] = set()
        for chunk, _score in hits:
            if len(sources) >= top_k:
                break
            key = (chunk.page, chunk.paragraph_id, chunk.text)
            if key in seen_exact:
                continue
            # Suppress nearly-identical overlapping chunks from the same paragraph
            if any(
                prev.page == chunk.page
                and prev.paragraph_id == chunk.paragraph_id
                and _token_jaccard(prev.text, chunk.text) >= 0.78
                for prev in matched_chunks
            ):
                continue
            seen_exact.add(key)
            matched_chunks.append(chunk)
            sources.append(
                SourceRef(
                    page=chunk.page,
                    paragraph_id=chunk.paragraph_id,
                    text=chunk.text,
                )
            )

        content = "\n\n".join(src.text for src in sources)
        return RetrieveResponseData(
            chapter_id=record.chapter_id,
            topic=_infer_topic(clean_query, matched_chunks, chapter_title=record.title),
            content=content,
            sources=sources,
            embedding_backend=embedder.backend_name,
        )

    def get_chapter(self, chapter_id: str) -> ChapterInfoData:
        record = self._require_chapter(chapter_id)
        pages = [
            PageSummary(
                page=p.page,
                page_count=p.page_count,
                page_source=p.page_source,
                filename=p.filename,
                file_kind=p.file_kind,
                ocr_status=p.ocr_status,
                char_count=len(p.cleaned_text or ""),
                paragraph_count=p.paragraph_count,
                error=p.error,
            )
            for p in sorted(record.pages, key=lambda x: x.page)
        ]
        return ChapterInfoData(
            chapter_id=record.chapter_id,
            title=record.title,
            status=record.status,
            pages=pages,
            paragraphs=record.paragraphs,
            chunk_count=len(record.chunks),
            ocr_backend=record.ocr_backend,
            embedding_backend=record.embedding_backend,
            warnings=record.warnings,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
