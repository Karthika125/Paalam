"""Pydantic schemas for the textbook processing and retrieval module."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

ChapterStatus = Literal["uploaded", "processed", "empty", "failed"]
PageSource = Literal["user_provided", "upload_sequence", "pdf_page"]
BlockType = Literal["paragraph", "heading", "figure_caption", "header", "diagram_label"]


class SourceRef(BaseModel):
    """Exact source reference compatible with the learning module contract."""

    page: int
    paragraph_id: str
    text: str


class ChunkRecord(BaseModel):
    """Stored textbook chunk with stable metadata."""

    chunk_id: str
    chapter_id: str
    page: int
    paragraph_id: str
    heading: Optional[str] = None
    block_type: BlockType = "paragraph"
    text: str


class ParagraphRecord(BaseModel):
    """Lightweight extracted paragraph stored per chapter."""

    page: int
    paragraph_id: str
    heading: Optional[str] = None
    block_type: BlockType = "paragraph"
    text: str


class UploadedPageRecord(BaseModel):
    """Metadata for a single uploaded textbook page image or PDF."""

    page: int
    # Number of textbook pages this upload covers (a PDF can cover several). Pages
    # page .. page + page_count - 1 are reserved for it, so citations never collide.
    page_count: int = 1
    page_source: PageSource
    filename: str
    stored_path: str
    content_type: str
    size_bytes: int
    file_kind: Literal["image", "pdf"] = "image"
    ocr_status: Literal["pending", "ok", "empty", "failed"] = "pending"
    raw_text: Optional[str] = None
    cleaned_text: Optional[str] = None
    paragraph_count: int = 0
    error: Optional[str] = None


class ChapterRecord(BaseModel):
    """Full persisted chapter record stored as JSON."""

    chapter_id: str
    title: Optional[str] = None
    status: ChapterStatus = "uploaded"
    pages: list[UploadedPageRecord] = Field(default_factory=list)
    paragraphs: list[ParagraphRecord] = Field(default_factory=list)
    chunks: list[ChunkRecord] = Field(default_factory=list)
    ocr_backend: Optional[str] = None
    embedding_backend: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


# --- API Request / Response models ---


class UploadResponseData(BaseModel):
    chapter_id: str
    title: Optional[str] = None
    page: int
    page_source: PageSource
    filename: str
    file_kind: Literal["image", "pdf"]
    size_bytes: int
    status: ChapterStatus
    total_pages: int


class ProcessRequest(BaseModel):
    chapter_id: str = Field(min_length=1, description="Document or chapter identifier returned by /upload")


class ProcessResponseData(BaseModel):
    chapter_id: str
    status: ChapterStatus
    pages_processed: int
    pages_empty: int
    pages_failed: int = 0
    paragraphs_extracted: int
    chunks_indexed: int
    ocr_backend: str
    embedding_backend: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)


class RetrieveRequest(BaseModel):
    chapter_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    top_k: int = Field(default=3, ge=1, le=20)


class RetrieveResponseData(BaseModel):
    chapter_id: str
    topic: str
    content: str
    sources: list[SourceRef] = Field(default_factory=list)
    embedding_backend: Optional[str] = None


class PageSummary(BaseModel):
    page: int
    page_count: int = 1
    page_source: PageSource
    filename: str
    file_kind: Literal["image", "pdf"]
    ocr_status: Literal["pending", "ok", "empty", "failed"]
    char_count: int
    paragraph_count: int
    error: Optional[str] = None


class ChapterInfoData(BaseModel):
    chapter_id: str
    title: Optional[str] = None
    status: ChapterStatus
    pages: list[PageSummary] = Field(default_factory=list)
    paragraphs: list[ParagraphRecord] = Field(default_factory=list)
    chunk_count: int = 0
    ocr_backend: Optional[str] = None
    embedding_backend: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
