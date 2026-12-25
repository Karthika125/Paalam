"""Text cleaning, block/heading/caption classification, paragraph segmentation, and chunking."""

import re
from typing import Optional

from .schemas import BlockType, ChunkRecord, ParagraphRecord

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_NOISE_LINE_RE = re.compile(r"^[\s|_~^`\\/*•·.,:;!?=\-\[\]{}()<>§†‡]+$")
_SOFT_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\n([a-z])")
_INLINE_SPACES_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_BLANK_LINE_SPLIT_RE = re.compile(r"\n\s*\n")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_NUMBERED_HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+([A-Z].*)")
_LIST_ITEM_RE = re.compile(r"^(?:[-*•·]|\d+[.)]|\([a-z0-9]+\))\s+")
_FIGURE_CAPTION_RE = re.compile(r"\b(?:figure|fig\.?)\s*\d+(?:\.\d+)?\b", re.IGNORECASE)
_FIGURE_CAPTION_START_RE = re.compile(r"^(?:figure|fig\.?)\s*\d+(?:\.\d+)?\b", re.IGNORECASE)
_PAGE_NUM_ONLY_RE = re.compile(r"^\d{1,4}$")
_TRAILING_PAGE_NUM_RE = re.compile(r"\s+\d{1,4}$")
# Repairs an OCR-split section number at the start of a heading line ("8. 5 CELL ORGANELLES"
# -> "8.5 CELL ORGANELLES"). Anchored and followed by a capitalised word, so body text such as
# "in 1665. 13 years later" or "pH 7. 5 ml" is never joined.
_SPLIT_SECTION_NUM_RE = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*\.)\s+(?=\d{1,2}(?:\.\d+)*\s+[A-Z])")
_SECTION_NUMBERED_RE = re.compile(r"^\d+\.\d+")
_LEADING_NUM_RE = re.compile(r"^\d{1,4}\s+")
_GLUED_SECTION_NUM_RE = re.compile(r"^(\d+(?:\.\d+)+)(?=[A-Z][a-z])")
_GLUED_SENTENCE_PERIOD_RE = re.compile(r"([a-z])\.([A-Z][a-z])")
_GLUED_FIGURE_NUM_RE = re.compile(r"\b(Figure|Fig\.)(\d)", re.IGNORECASE)

_FINITE_VERBS = frozenset(
    {
        "is", "are", "was", "were", "be", "been", "being",
        "has", "have", "had", "do", "does", "did",
        "can", "could", "will", "would", "shall", "should", "may", "might",
        "produce", "produces", "protect", "protects", "control", "controls",
        "called", "known", "found", "made", "contains", "contain", "shows", "show",
        "enables", "enable", "arranged", "lies", "lie", "buried", "varies",
    }
)
_MINOR_WORDS = frozenset(
    {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}
)


def _norm_alpha(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _looks_like_heading_line(line: str) -> bool:
    """Short, no sentence punctuation at the end, and every significant word capitalised
    (Title Case or ALL CAPS). Used so the split-number repair never touches body text such
    as "2. 5 Cells were counted in each sample."."""
    if len(line) > 90 or line.rstrip().endswith((".", ",", ";", ":", "?", "!")):
        return False
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]*", line) if w.lower() not in _MINOR_WORDS]
    return bool(words) and all(w[0].isupper() for w in words)


def clean_ocr_text(raw_text: str) -> str:
    """Remove obvious OCR noise and normalize whitespace while preserving textbook meaning."""
    if not raw_text:
        return ""

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS_RE.sub("", text)
    text = text.replace("\u00ad", "").replace("\u200b", "").replace("\ufeff", "")
    text = _SOFT_HYPHEN_BREAK_RE.sub(r"\1\2", text)

    cleaned_lines: list[str] = []
    for line in text.split("\n"):
        normalized = _INLINE_SPACES_RE.sub(" ", line).strip()
        if not normalized:
            cleaned_lines.append("")
            continue
        if _NOISE_LINE_RE.match(normalized):
            continue
        # Narrow, deterministic spacing repairs that do not touch scientific terms
        if _looks_like_heading_line(normalized):
            normalized = _SPLIT_SECTION_NUM_RE.sub(r"\1", normalized)
        normalized = _GLUED_SECTION_NUM_RE.sub(r"\1 ", normalized)
        normalized = _GLUED_SENTENCE_PERIOD_RE.sub(r"\1. \2", normalized)
        normalized = _GLUED_FIGURE_NUM_RE.sub(r"\1 \2", normalized)
        cleaned_lines.append(normalized)

    joined = "\n".join(cleaned_lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def is_figure_caption(block: str) -> bool:
    """Detect figure/diagram captions such as 'Figure 8.4 Fluid mosaic model...'."""
    stripped = block.strip()
    if not stripped:
        return False
    if _FIGURE_CAPTION_START_RE.match(stripped):
        return True
    # Also detect short caption lines preceded by a diagram label like
    # "Cholesterol Figure 8.4 Fluid mosaic model of plasma membrane"
    if len(stripped) <= 160 and _FIGURE_CAPTION_RE.search(stripped):
        if not stripped.startswith(("(", "[")) and "(" not in stripped[: stripped.lower().find("fig") + 1]:
            prefix = _FIGURE_CAPTION_RE.split(stripped, maxsplit=1)[0].strip()
            if len(prefix.split()) <= 3 and "." not in prefix:
                return True
    return False


def is_running_header_or_page_number(
    block: str,
    chapter_title: Optional[str] = None,
    block_index: int = 0,
    total_blocks: int = 1,
) -> bool:
    """Detect printed page numbers and running chapter headers at top/bottom of pages."""
    stripped = block.strip()
    if not stripped:
        return False
    if _PAGE_NUM_ONLY_RE.match(stripped):
        return True

    near_edge = block_index <= 1 or block_index >= max(total_blocks - 2, 0)
    if not near_edge or len(stripped) > 90 or "\n" in stripped:
        return False

    without_trailing_num = _TRAILING_PAGE_NUM_RE.sub("", stripped).strip()
    alpha_chars = [c for c in without_trailing_num if c.isalpha()]
    if not alpha_chars:
        return False
    # A section-numbered line ("8.5 CELL ORGANELLES") is a real heading, never a running header.
    if _SECTION_NUMBERED_RE.match(without_trailing_num):
        return False
    had_page_number = without_trailing_num != stripped
    core = _LEADING_NUM_RE.sub("", without_trailing_num).strip()
    had_page_number = had_page_number or core != without_trailing_num

    # The chapter title on its own, optionally with a page number (handles OCR like "CELL:THEUNITOFLIFE 93").
    # Only a near-exact match counts, so body text that merely mentions the title is kept.
    if chapter_title and chapter_title.strip():
        norm_title = _norm_alpha(chapter_title)
        norm_core = _norm_alpha(core)
        if norm_title and len(norm_title) >= 6 and norm_title in norm_core and len(norm_core) - len(norm_title) <= 4:
            return True

    # ALL-CAPS banner near the page edge, but only with a header signal: a page or chapter
    # number ("8 CELL: THE UNIT OF LIFE", "CELL ORGANELLES 93") or a colon ("CELL: THE UNIT OF LIFE").
    # A plain ALL-CAPS line is left for is_heading, because section headings look the same.
    if core.isupper() and len(core.split()) >= 2 and (had_page_number or ":" in core):
        return True
    if core.isupper() and ":" in core and len(alpha_chars) >= 8:
        return True

    return False


def is_heading(block: str) -> bool:
    """Heuristic detection for section/subsection headings while protecting body text & acronyms."""
    stripped = block.strip()
    if not stripped or len(stripped) > 90 or "\n" in stripped:
        return False
    if stripped.endswith((".", ";", ",")):
        return False
    if is_figure_caption(stripped):
        return False

    num_match = _NUMBERED_HEADING_RE.match(stripped)
    if num_match:
        rest = num_match.group(2).strip()
        # Reject ALL-CAPS chapter banner like "8 CELL: THE UNIT OF LIFE"
        if rest.isupper() and (":" in rest or len(rest.split()) >= 4):
            return False
        # Require a short heading phrase, not a numbered full sentence
        if len(rest.split()) <= 10 and not rest.endswith("."):
            return True
        return False

    words = stripped.split()
    if len(words) < 2 or len(words) > 8:
        return False

    alpha_chars = [c for c in stripped if c.isalpha()]
    if not alpha_chars:
        return False

    lower_words = {w.strip("():-?").lower() for w in words}
    if lower_words & _FINITE_VERBS:
        return False

    if stripped.isupper() and len(words) >= 2 and ":" not in stripped:
        return True

    significant = [w.strip("():-?") for w in words if w.strip("():-?").lower() not in _MINOR_WORDS]
    if (
        len(significant) >= 2
        and sum(1 for w in significant if w and w[0].isupper()) / len(significant) >= 0.75
    ):
        return True
    return False


def is_diagram_label(block: str, near_caption: bool = False) -> bool:
    """Detect short isolated diagram labels (e.g. 'Sugar', 'Phospholipid bilayer', 'Cholesterol')."""
    stripped = block.strip()
    if not stripped or is_figure_caption(stripped) or _NUMBERED_HEADING_RE.match(stripped):
        return False
    if stripped.endswith((".", "!", "?", ";")):
        return False
    lines = [ln.strip() for ln in stripped.split("\n") if ln.strip()]
    if not lines:
        return False
    words = stripped.split()
    lower_words = {w.strip("():-?").lower() for w in words}
    if lower_words & _FINITE_VERBS:
        return False
    # Single-word or very short label near a figure caption (or multi-line stack of short labels)
    if near_caption and len(words) <= 6 and all(len(ln.split()) <= 3 for ln in lines):
        return True
    if len(lines) >= 2 and len(words) <= 8 and all(len(ln.split()) <= 2 for ln in lines):
        return True
    return False


def _unwrap_block(block: str) -> str:
    """Collapse wrapped lines within a paragraph while keeping bullet list breaks."""
    lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
    if not lines:
        return ""
    if any(_LIST_ITEM_RE.match(ln) for ln in lines):
        return "\n".join(lines)
    return _INLINE_SPACES_RE.sub(" ", " ".join(lines)).strip()


def split_long_text(text: str, max_chars: int = 600, overlap_chars: int = 80) -> list[str]:
    """Split long paragraph text into manageable chunks along sentence/word boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = _SENTENCE_SPLIT_RE.split(cleaned)
    chunks: list[str] = []
    current = ""

    def _hard_split_token(token: str) -> list[str]:
        return [token[i : i + max_chars] for i in range(0, len(token), max_chars)]

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            words = sentence.split()
            part = ""
            for word in words:
                if len(word) > max_chars:
                    if part:
                        chunks.append(part)
                        part = ""
                    pieces = _hard_split_token(word)
                    chunks.extend(pieces[:-1])
                    part = pieces[-1]
                    continue
                candidate = f"{part} {word}".strip()
                if len(candidate) <= max_chars:
                    part = candidate
                else:
                    if part:
                        chunks.append(part)
                    if overlap_chars > 0 and part and " " in part[-overlap_chars:]:
                        tail = part[-overlap_chars:].split(" ", 1)[-1].strip()
                        candidate_overlap = f"{tail} {word}".strip()
                        part = candidate_overlap if len(candidate_overlap) <= max_chars else word
                    else:
                        part = word
            if part:
                chunks.append(part)
            continue

        candidate = f"{current} {sentence}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
                if overlap_chars > 0 and " " in current[-overlap_chars:]:
                    tail = current[-overlap_chars:].split(" ", 1)[-1].strip()
                    # Only include overlap when it leaves meaningful room for the new sentence
                    candidate_with_overlap = f"{tail} {sentence}".strip()
                    if len(candidate_with_overlap) <= max_chars and len(tail) < len(sentence):
                        current = candidate_with_overlap
                    else:
                        current = sentence
                else:
                    current = sentence
            else:
                current = sentence

    if current:
        chunks.append(current)
    return chunks


def _classify_block(
    raw_block: str,
    unwrapped_block: str,
    block_idx: int,
    total_blocks: int,
    has_caption_ahead: bool,
    chapter_title: Optional[str],
) -> BlockType:
    if is_running_header_or_page_number(
        unwrapped_block,
        chapter_title=chapter_title,
        block_index=block_idx,
        total_blocks=total_blocks,
    ):
        return "header"
    if is_figure_caption(unwrapped_block):
        return "figure_caption"
    if is_diagram_label(raw_block, near_caption=has_caption_ahead):
        return "diagram_label"
    if is_heading(unwrapped_block):
        return "heading"
    return "paragraph"


def segment_page_text(
    chapter_id: str,
    page: int,
    raw_text: str,
    start_paragraph_index: int = 1,
    max_chunk_chars: int = 600,
    overlap_chars: int = 80,
    initial_heading: Optional[str] = None,
    chapter_title: Optional[str] = None,
) -> tuple[str, list[ParagraphRecord], list[ChunkRecord], int, Optional[str]]:
    """Clean OCR text, classify blocks, extract headings/paragraphs/captions, and create chunks.

    Returns:
        (cleaned_text, paragraphs, chunks, next_paragraph_index, final_heading)
    """
    cleaned_text = clean_ocr_text(raw_text)
    if not cleaned_text:
        return "", [], [], start_paragraph_index, initial_heading

    raw_splits = [blk.strip() for blk in _BLANK_LINE_SPLIT_RE.split(cleaned_text) if blk.strip()]
    paired_blocks = [(raw_blk, _unwrap_block(raw_blk)) for raw_blk in raw_splits]
    paired_blocks = [(raw_blk, unwr) for raw_blk, unwr in paired_blocks if unwr]
    if not paired_blocks:
        return "", [], [], start_paragraph_index, initial_heading

    total_blocks = len(paired_blocks)
    paragraphs: list[ParagraphRecord] = []
    chunks: list[ChunkRecord] = []
    current_heading: Optional[str] = initial_heading
    para_idx = start_paragraph_index

    # First pass: classify each block so diagram labels just before captions are detected cleanly
    block_types: list[BlockType] = []
    for idx, (raw_blk, unwrapped) in enumerate(paired_blocks):
        lookahead = [unwr for _, unwr in paired_blocks[idx + 1 : idx + 4]]
        has_caption_ahead = any(is_figure_caption(nxt) for nxt in lookahead)
        block_types.append(
            _classify_block(raw_blk, unwrapped, idx, total_blocks, has_caption_ahead, chapter_title)
        )

    # Avoid mislabeling a diagram label block if there's a standalone single-word label followed by prose
    # (already covered because has_caption_ahead only triggers within 3 blocks of a Figure caption).
    for idx, ((_raw_blk, unwrapped), btype) in enumerate(zip(paired_blocks, block_types)):
        paragraph_id = f"p{para_idx}"
        para_idx += 1

        if btype == "header":
            # Keep running headers/page numbers in `paragraphs` for traceability, never as section heading or chunk
            paragraphs.append(
                ParagraphRecord(
                    page=page,
                    paragraph_id=paragraph_id,
                    heading=None,
                    block_type="header",
                    text=unwrapped,
                )
            )
            continue

        if btype == "heading":
            current_heading = unwrapped
            paragraphs.append(
                ParagraphRecord(
                    page=page,
                    paragraph_id=paragraph_id,
                    heading=unwrapped,
                    block_type="heading",
                    text=unwrapped,
                )
            )
            continue

        heading_value = current_heading
        paragraphs.append(
            ParagraphRecord(
                page=page,
                paragraph_id=paragraph_id,
                heading=heading_value,
                block_type=btype,
                text=unwrapped,
            )
        )

        # Keep diagram labels in paragraph metadata without letting tiny labels crowd top retrieval slots
        if btype == "diagram_label":
            continue

        pieces = split_long_text(unwrapped, max_chars=max_chunk_chars, overlap_chars=overlap_chars)
        for piece_idx, piece in enumerate(pieces, start=1):
            chunk_id = (
                f"{chapter_id}:{page}:{paragraph_id}"
                if len(pieces) == 1
                else f"{chapter_id}:{page}:{paragraph_id}_c{piece_idx}"
            )
            chunks.append(
                ChunkRecord(
                    chunk_id=chunk_id,
                    chapter_id=chapter_id,
                    page=page,
                    paragraph_id=paragraph_id,
                    heading=heading_value,
                    block_type=btype,
                    text=piece,
                )
            )

    # If a page only contained headings/labels (no body or caption chunks), keep non-header blocks searchable
    if not chunks:
        for para in paragraphs:
            if para.block_type == "header":
                continue
            chunks.append(
                ChunkRecord(
                    chunk_id=f"{chapter_id}:{page}:{para.paragraph_id}",
                    chapter_id=chapter_id,
                    page=page,
                    paragraph_id=para.paragraph_id,
                    heading=para.heading,
                    block_type="heading" if para.block_type == "heading" else "paragraph",
                    text=para.text,
                )
            )

    return cleaned_text, paragraphs, chunks, para_idx, current_heading
