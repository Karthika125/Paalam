"""FastAPI router for textbook upload, processing, retrieval, and chapter inspection."""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.schemas import Envelope, ok

from .config import get_config
from .schemas import (
    ChapterInfoData,
    ProcessRequest,
    ProcessResponseData,
    RetrieveRequest,
    RetrieveResponseData,
    UploadResponseData,
)
from .service import TextbookService, TextbookServiceError

router = APIRouter(prefix="/api/textbook", tags=["textbook"])


def get_textbook_service() -> TextbookService:
    """Dependency factory so tests can override with isolated temp dirs and mocks."""
    return TextbookService(config=get_config())


@router.post("/upload", response_model=Envelope[UploadResponseData], status_code=201)
async def upload_textbook_page(
    file: UploadFile = File(..., description="Textbook page image (PNG/JPG/WEBP/BMP/TIFF) or text-based PDF"),
    chapter_id: Optional[str] = Form(default=None, description="Optional chapter identifier to append or reuse"),
    chapter_title: Optional[str] = Form(default=None, description="Optional chapter title, e.g. 'Cell: The Unit of Life'"),
    page: Optional[int] = Form(default=None, description="Optional textbook page number (1-based)"),
    service: TextbookService = Depends(get_textbook_service),
) -> Envelope[UploadResponseData]:
    """Upload a textbook page image (or PDF) and store it locally for processing."""
    try:
        max_bytes = service.config.max_upload_bytes
        data = await file.read(max_bytes + 1)
        # upload_page does file I/O and may wait for a chapter that is being processed,
        # so it runs in the threadpool instead of blocking the event loop.
        result = await run_in_threadpool(
            service.upload_page,
            filename=file.filename or "page",
            content_type=file.content_type or "",
            data=data,
            chapter_id=chapter_id,
            chapter_title=chapter_title,
            page=page,
        )
        return ok(result)
    except TextbookServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/process", response_model=Envelope[ProcessResponseData])
def process_textbook_chapter(
    request: ProcessRequest,
    service: TextbookService = Depends(get_textbook_service),
) -> Envelope[ProcessResponseData]:
    """Run OCR, cleaning, paragraph extraction, chunking, embedding, and FAISS indexing."""
    try:
        result = service.process_chapter(request.chapter_id)
        return ok(result)
    except TextbookServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/retrieve", response_model=Envelope[RetrieveResponseData])
def retrieve_textbook_passages(
    request: RetrieveRequest,
    service: TextbookService = Depends(get_textbook_service),
) -> Envelope[RetrieveResponseData]:
    """Retrieve the most relevant textbook passages and source references for a query."""
    try:
        result = service.retrieve(
            chapter_id=request.chapter_id,
            query=request.query,
            top_k=request.top_k,
        )
        return ok(result)
    except TextbookServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{chapter_id}", response_model=Envelope[ChapterInfoData])
def get_textbook_chapter(
    chapter_id: str,
    service: TextbookService = Depends(get_textbook_service),
) -> Envelope[ChapterInfoData]:
    """Return lightweight metadata, page status, and extracted paragraphs for a chapter."""
    try:
        result = service.get_chapter(chapter_id)
        return ok(result)
    except TextbookServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
