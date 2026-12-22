"""Local filesystem persistence for textbook uploads, chapters, and indexes."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Optional
import uuid

from .config import TextbookConfig
from .schemas import ChapterRecord

CHAPTER_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "con", "prn", "aux", "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)
_MAX_FILENAME_STEM_LEN = 80


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(text: str, max_len: int = 40) -> str:
    """Convert arbitrary text into a URL- and filesystem-safe lowercase slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not cleaned:
        return "chapter"
    return cleaned[:max_len].strip("-") or "chapter"


def validate_chapter_id(chapter_id: str) -> str:
    """Validate chapter_id to prevent path traversal and invalid names."""
    value = chapter_id.strip()
    if not CHAPTER_ID_PATTERN.match(value) or value in _WINDOWS_RESERVED_NAMES:
        raise ValueError(
            "Invalid chapter_id. Use 1-64 lowercase letters, digits, hyphens, or underscores (no reserved names)."
        )
    return value


def generate_chapter_id(title_or_filename: str) -> str:
    """Generate a unique, human-readable chapter identifier."""
    stem = Path(title_or_filename).stem if "." in title_or_filename else title_or_filename
    base = slugify(stem, max_len=36)
    suffix = uuid.uuid4().hex[:8]
    return f"{base}-{suffix}"


def sanitize_filename(filename: str) -> str:
    """Strip directory components, unsafe characters, and excessive length from an upload filename."""
    base = Path(filename).name
    sanitized = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not sanitized:
        return "page"
    path = Path(sanitized)
    stem = path.stem[:_MAX_FILENAME_STEM_LEN].rstrip("._") or "page"
    suffix = path.suffix[:16]
    return f"{stem}{suffix}"


class ChapterStore:
    """Simple JSON + file store under the configured data directory."""

    def __init__(self, config: TextbookConfig) -> None:
        self.config = config
        self.config.ensure_dirs()

    def chapter_path(self, chapter_id: str) -> Path:
        safe_id = validate_chapter_id(chapter_id)
        return self.config.chapters_dir / f"{safe_id}.json"

    def upload_dir(self, chapter_id: str) -> Path:
        safe_id = validate_chapter_id(chapter_id)
        path = self.config.uploads_dir / safe_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def index_dir(self, chapter_id: str) -> Path:
        safe_id = validate_chapter_id(chapter_id)
        path = self.config.indexes_dir / safe_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def exists(self, chapter_id: str) -> bool:
        try:
            return self.chapter_path(chapter_id).exists()
        except ValueError:
            return False

    def save_upload(self, chapter_id: str, page: int, filename: str, content: bytes) -> Path:
        safe_name = sanitize_filename(filename)
        dest = self.upload_dir(chapter_id) / f"page_{page:03d}_{safe_name}"
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(content)
        os.replace(tmp, dest)
        return dest

    def save_chapter(self, record: ChapterRecord) -> Path:
        path = self.chapter_path(record.chapter_id)
        tmp = path.with_suffix(".json.tmp")
        payload = json.dumps(record.model_dump(), ensure_ascii=False, indent=2)
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, path)
        return path

    def load_chapter(self, chapter_id: str) -> Optional[ChapterRecord]:
        path = self.chapter_path(chapter_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return ChapterRecord.model_validate(data)
