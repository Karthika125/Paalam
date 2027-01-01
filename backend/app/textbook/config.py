"""Configuration for the textbook processing and retrieval module."""

from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_ROOT / ".env")


def _parse_origins(raw: str) -> list[str]:
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    return origins or [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def _resolve_data_dir(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute():
        return path
    return (BACKEND_ROOT / path).resolve()


@dataclass
class TextbookConfig:
    """Runtime settings read from environment variables."""

    data_dir: Path = field(default_factory=lambda: _resolve_data_dir(os.getenv("TEXTBOOK_DATA_DIR", "data")))
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("TEXTBOOK_MAX_UPLOAD_MB", "15")))
    ocr_backend: str = field(default_factory=lambda: os.getenv("TEXTBOOK_OCR_BACKEND", "rapidocr").strip().lower())
    tesseract_cmd: str = field(default_factory=lambda: os.getenv("TESSERACT_CMD", "").strip())
    embedding_backend: str = field(
        default_factory=lambda: os.getenv("TEXTBOOK_EMBEDDING_BACKEND", "auto").strip().lower()
    )
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_embedding_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001").strip()
    )
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", "").strip())
    openai_embedding_model: str = field(
        default_factory=lambda: os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small").strip()
    )
    gemini_min_score: float = field(default_factory=lambda: float(os.getenv("TEXTBOOK_GEMINI_MIN_SCORE", "0.0")))
    ocr_word_split: bool = field(
        default_factory=lambda: os.getenv("TEXTBOOK_OCR_WORD_SPLIT", "true").strip().lower() not in {"0", "false", "no"}
    )
    chunk_max_chars: int = field(default_factory=lambda: int(os.getenv("TEXTBOOK_CHUNK_MAX_CHARS", "600")))
    chunk_overlap_chars: int = field(default_factory=lambda: int(os.getenv("TEXTBOOK_CHUNK_OVERLAP_CHARS", "80")))
    cors_origins: list[str] = field(default_factory=lambda: _parse_origins(os.getenv("CORS_ALLOW_ORIGINS", "")))

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def chapters_dir(self) -> Path:
        return self.data_dir / "chapters"

    @property
    def indexes_dir(self) -> Path:
        return self.data_dir / "indexes"

    def ensure_dirs(self) -> None:
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.chapters_dir.mkdir(parents=True, exist_ok=True)
        self.indexes_dir.mkdir(parents=True, exist_ok=True)


def get_config() -> TextbookConfig:
    """Return a fresh config reflecting current environment variables."""
    return TextbookConfig()
