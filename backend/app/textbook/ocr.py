"""OCR service interface and lightweight local implementations."""

from dataclasses import dataclass, field
from pathlib import Path
import re
import statistics
import subprocess
from typing import Optional, Protocol

from .config import TextbookConfig

_LINE_SECTION_NUM_RE = re.compile(r"^(\d+(?:\s*\.\s*\d+)+)\s*([A-Z])")
_FIGURE_CAPTION_START_RE = re.compile(r"^(?:figure|fig\.?)\s*\d+", re.IGNORECASE)
_PAGE_NUMBER_ONLY_RE = re.compile(r"^\d{1,4}$")


class OCRError(RuntimeError):
    """Raised when the OCR engine fails to process a document page."""


@dataclass
class OCRLine:
    """Single recognized text line with layout metadata from OCR."""

    text: str
    score: float
    left: float
    top: float
    right: float
    bottom: float
    height: float


@dataclass
class OCRResult:
    """Raw text and optional line-layout metadata extracted from a single page."""

    text: str
    backend: str
    warning: Optional[str] = None
    lines: list[OCRLine] = field(default_factory=list)


class OCRService(Protocol):
    """Minimal swappable interface for textbook page OCR."""

    backend_name: str

    def extract(self, image_path: Path) -> OCRResult:
        ...


def _build_ocr_lines(items: list[tuple[list[list[float]], str, float]]) -> list[OCRLine]:
    entries: list[OCRLine] = []
    for box, text, score in items:
        cleaned = (text or "").strip()
        if not cleaned:
            continue
        if score < 0.30 and len(cleaned) <= 2 and not cleaned.isalnum():
            continue
        xs = [float(pt[0]) for pt in box]
        ys = [float(pt[1]) for pt in box]
        top, bottom = min(ys), max(ys)
        left, right = min(xs), max(xs)
        height = max(bottom - top, 1.0)
        entries.append(
            OCRLine(
                text=cleaned,
                score=float(score),
                left=left,
                top=top,
                right=right,
                bottom=bottom,
                height=height,
            )
        )

    if not entries:
        return []

    median_height = statistics.median(e.height for e in entries)
    entries.sort(key=lambda e: ((e.top + e.bottom) / 2.0, e.left))

    grouped: list[dict] = []
    line_tol = max(median_height * 0.55, 4.0)
    for entry in entries:
        center_y = (entry.top + entry.bottom) / 2.0
        if grouped and abs(center_y - grouped[-1]["center_y"]) <= line_tol:
            line = grouped[-1]
            # Avoid merging far-apart header text and printed page number into one line
            gap = entry.left - line["right"]
            if gap > median_height * 3.0 and (
                _PAGE_NUMBER_ONLY_RE.match(entry.text)
                or _PAGE_NUMBER_ONLY_RE.match(line["items"][-1].text)
            ):
                grouped.append(
                    {
                        "items": [entry],
                        "left": entry.left,
                        "right": entry.right,
                        "top": entry.top,
                        "bottom": entry.bottom,
                        "center_y": center_y,
                    }
                )
            else:
                line["items"].append(entry)
                line["left"] = min(line["left"], entry.left)
                line["right"] = max(line["right"], entry.right)
                line["top"] = min(line["top"], entry.top)
                line["bottom"] = max(line["bottom"], entry.bottom)
                line["center_y"] = statistics.mean((it.top + it.bottom) / 2.0 for it in line["items"])
        else:
            grouped.append(
                {
                    "items": [entry],
                    "left": entry.left,
                    "right": entry.right,
                    "top": entry.top,
                    "bottom": entry.bottom,
                    "center_y": center_y,
                }
            )

    grouped.sort(key=lambda ln: (ln["top"], ln["left"]))
    merged_lines: list[OCRLine] = []
    for grp in grouped:
        items_sorted = sorted(grp["items"], key=lambda it: it.left)
        text = " ".join(it.text for it in items_sorted).strip()
        if not text:
            continue
        avg_score = statistics.mean(it.score for it in items_sorted)
        merged_lines.append(
            OCRLine(
                text=text,
                score=avg_score,
                left=grp["left"],
                top=grp["top"],
                right=grp["right"],
                bottom=grp["bottom"],
                height=max(grp["bottom"] - grp["top"], 1.0),
            )
        )
    return merged_lines


def _estimate_body_margins(lines: list[OCRLine]) -> tuple[Optional[float], Optional[float], float]:
    if not lines:
        return None, None, 16.0
    med_h = statistics.median(ln.height for ln in lines)
    wide_lines = [ln for ln in lines if len(ln.text) >= 28]
    if len(wide_lines) < 3:
        return None, None, med_h
    left_margin = min(ln.left for ln in wide_lines)
    # 90th percentile right edge avoids a single outlier line skewing paragraph end detection
    rights = sorted(ln.right for ln in wide_lines)
    right_margin = rights[int(len(rights) * 0.85)]
    return left_margin, right_margin, med_h


def _is_paragraph_break_before(
    prev: OCRLine,
    curr: OCRLine,
    left_margin: Optional[float],
    right_margin: Optional[float],
    median_height: float,
) -> bool:
    if (curr.top - prev.bottom) > max(median_height * 1.15, 10.0):
        return True
    if _FIGURE_CAPTION_START_RE.match(curr.text) or _FIGURE_CAPTION_START_RE.match(prev.text):
        return True
    if _LINE_SECTION_NUM_RE.match(curr.text) or _LINE_SECTION_NUM_RE.match(prev.text):
        return True
    if _PAGE_NUMBER_ONLY_RE.match(prev.text) or _PAGE_NUMBER_ONLY_RE.match(curr.text):
        return True
    # NCERT body paragraphs often use either first-line indent or a short preceding line ending a sentence
    if left_margin is not None and right_margin is not None:
        if (
            len(curr.text) >= 20
            and (curr.left - left_margin) >= median_height * 0.65
            and (prev.left - left_margin) < median_height * 0.45
        ):
            return True
        if (
            prev.text.endswith((".", "!", "?"))
            and (right_margin - prev.right) >= median_height * 2.2
            and len(curr.text) >= 15
            and curr.text[0].isupper()
        ):
            return True
    return False


def format_ocr_lines_to_text(lines: list[OCRLine]) -> str:
    """Format ordered OCRLine objects into text preserving paragraphs, headers, and captions."""
    if not lines:
        return ""
    left_margin, right_margin, med_h = _estimate_body_margins(lines)
    parts: list[str] = [lines[0].text]
    for prev, curr in zip(lines, lines[1:]):
        if _is_paragraph_break_before(prev, curr, left_margin, right_margin, med_h):
            parts.append("\n\n" + curr.text)
        else:
            parts.append("\n" + curr.text)
    return "".join(parts)


def group_ocr_boxes_to_text(items: list[tuple[list[list[float]], str, float]]) -> str:
    """Convert OCR bounding-box detections into text with preserved line/paragraph breaks."""
    return format_ocr_lines_to_text(_build_ocr_lines(items))


def _load_image_bgr(image_path: Path):
    import cv2
    import numpy as np

    raw = np.frombuffer(image_path.read_bytes(), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        raise OCRError(f"Failed to decode image: {image_path.name}")
    return img


def _prepare_image_for_ocr(img):
    """Selectively upscale lower-resolution scans; cap very large phone captures."""
    import cv2

    h, w = img.shape[:2]
    long_side = max(h, w)
    if long_side <= 0:
        return img, 1.0
    # Upscaling 850x1140 -> 1700x2280 markedly improved RapidOCR recall and word-gap clarity
    if long_side < 1800:
        scale = min(2.0, 2200.0 / float(long_side))
        if scale > 1.05:
            return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC), scale
    elif long_side > 2600:
        scale = 2400.0 / float(long_side)
        return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), scale
    return img, 1.0


def _crop_rotated_box(img, points):
    """Perspective-crop a 4-point OCR detection box so slightly tilted lines are straightened."""
    import cv2
    import numpy as np

    pts = np.array(points, dtype=np.float32)
    if pts.shape != (4, 2):
        xs = pts[:, 0]
        ys = pts[:, 1]
        x0, x1 = max(0, int(xs.min())), min(img.shape[1], int(xs.max()))
        y0, y1 = max(0, int(ys.min())), min(img.shape[0], int(ys.max()))
        return img[y0:y1, x0:x1]

    # Order points: top-left, top-right, bottom-right, bottom-left
    width_a = np.linalg.norm(pts[2] - pts[3])
    width_b = np.linalg.norm(pts[1] - pts[0])
    height_a = np.linalg.norm(pts[1] - pts[2])
    height_b = np.linalg.norm(pts[0] - pts[3])
    max_w = max(int(round(max(width_a, width_b))), 1)
    max_h = max(int(round(max(height_a, height_b))), 1)

    dst = np.array(
        [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(pts, dst)
    return cv2.warpPerspective(img, matrix, (max_w, max_h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def split_line_into_word_crops(line_bgr, pad_x: int = 3, pad_y: int = 2) -> list:
    """Split a light-background printed text line into individual word crops at ink whitespace gaps.

    Using physical pixel gaps avoids dictionary/regex guessing that can corrupt scientific terms
    (e.g., mRNA, ATPase, CO2, 80S, F0-F1, pH).
    """
    import cv2
    import numpy as np

    if line_bgr is None or line_bgr.size == 0:
        return []
    line_gray = cv2.cvtColor(line_bgr, cv2.COLOR_BGR2GRAY)
    h, w = line_gray.shape[:2]
    if h < 10 or w < 18:
        return [line_bgr]

    # Skip ink-gap splitting for dark/inverted text regions (e.g., colored diagram boxes)
    border_pixels = np.concatenate([line_gray[0, :], line_gray[-1, :], line_gray[:, 0], line_gray[:, -1]])
    if float(np.median(border_pixels)) < 130.0:
        return [line_bgr]

    _, bw = cv2.threshold(line_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    col_ink = (bw > 0).sum(axis=0)
    ink_xs = np.where(col_ink > 0)[0]
    if len(ink_xs) == 0:
        return []

    runs: list[tuple[int, int]] = []
    start: Optional[int] = None
    for x in range(int(ink_xs[0]), int(ink_xs[-1]) + 1):
        if col_ink[x] == 0 and start is None:
            start = x
        elif col_ink[x] > 0 and start is not None:
            runs.append((start, x))
            start = None

    if not runs:
        return [line_bgr]

    widths = np.array([end - s for s, end in runs], dtype=np.float32)
    sorted_widths = np.sort(widths)
    base_kern = float(np.median(sorted_widths[: max(1, int(len(sorted_widths) * 0.6))]))
    gap_thresh = max(base_kern * 1.9, h * 0.16, 5.0)
    splits = [(s, end) for (s, end) in runs if (end - s) >= gap_thresh]
    if not splits:
        return [line_bgr]

    def _pad_crop(x0: int, x1: int):
        crop = line_bgr[:, x0:x1]
        return cv2.copyMakeBorder(crop, pad_y, pad_y, 6, 6, cv2.BORDER_CONSTANT, value=(255, 255, 255))

    crops = []
    cur_x = max(0, int(ink_xs[0]) - pad_x)
    for s, end in splits:
        x1 = min(w, s + pad_x)
        if x1 - cur_x >= 4:
            crops.append(_pad_crop(cur_x, x1))
        cur_x = max(0, end - pad_x)
    final_x1 = min(w, int(ink_xs[-1]) + pad_x)
    if final_x1 - cur_x >= 4:
        crops.append(_pad_crop(cur_x, final_x1))

    return crops or [line_bgr]


class RapidOCRService:
    """Default local OCR backend using rapidocr-onnxruntime (no system binary required)."""

    backend_name = "rapidocr"

    def __init__(self, use_word_split: bool = True, min_word_score: float = 0.42) -> None:
        self._engine = None
        self.use_word_split = use_word_split
        self.min_word_score = min_word_score

    def _get_engine(self):
        if self._engine is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError as exc:
                raise OCRError(
                    "RapidOCR is not installed. Run: pip install rapidocr-onnxruntime"
                ) from exc
            self._engine = RapidOCR()
        return self._engine

    def _extract_with_word_split(self, engine, img) -> list[tuple[list[list[float]], str, float]]:
        det_boxes, _ = engine(img, use_det=True, use_cls=False, use_rec=False)
        if not det_boxes:
            return []

        all_crops = []
        line_meta: list[tuple[list[list[float]], int, int]] = []
        for box in det_boxes:
            line_bgr = _crop_rotated_box(img, box)
            crops = split_line_into_word_crops(line_bgr)
            if not crops:
                continue
            start_idx = len(all_crops)
            all_crops.extend(crops)
            line_meta.append((box, start_idx, len(all_crops)))

        if not all_crops:
            return []

        rec_res, _ = engine.text_rec(all_crops)
        if not rec_res:
            return []

        items: list[tuple[list[list[float]], str, float]] = []
        for box, start_idx, end_idx in line_meta:
            words: list[str] = []
            scores: list[float] = []
            for text, score in rec_res[start_idx:end_idx]:
                cleaned = (text or "").strip()
                score_val = float(score)
                if not cleaned:
                    continue
                if score_val < self.min_word_score:
                    continue
                words.append(cleaned)
                scores.append(score_val)
            if words:
                joined = " ".join(words)
                items.append((box, joined, statistics.mean(scores)))
        return items

    def _extract_standard(self, engine, img) -> list[tuple[list[list[float]], str, float]]:
        result, _ = engine(img)
        if not result:
            return []
        items = []
        for row in result:
            if len(row) >= 3:
                items.append((row[0], row[1], float(row[2])))
        return items

    def extract(self, image_path: Path) -> OCRResult:
        if not image_path.exists():
            raise OCRError(f"Image file not found: {image_path.name}")
        try:
            engine = self._get_engine()
            img = _load_image_bgr(image_path)
            prepared, _scale = _prepare_image_for_ocr(img)
            if self.use_word_split and hasattr(engine, "text_rec"):
                items = self._extract_with_word_split(engine, prepared)
                # Safety fallback if word splitting produced nothing on an unusual image
                if not items:
                    items = self._extract_standard(engine, prepared)
            else:
                items = self._extract_standard(engine, prepared)
        except OCRError:
            raise
        except Exception as exc:
            raise OCRError(f"RapidOCR failed on {image_path.name}: {exc}") from exc

        if not items:
            return OCRResult(
                text="",
                backend=self.backend_name,
                warning="No readable text detected on this page.",
                lines=[],
            )

        lines = _build_ocr_lines(items)
        text = format_ocr_lines_to_text(lines)
        warning = None if text.strip() else "No readable text detected on this page."
        return OCRResult(text=text, backend=self.backend_name, warning=warning, lines=lines)


class TesseractOCRService:
    """Optional OCR backend calling a locally installed tesseract binary."""

    backend_name = "tesseract"

    def __init__(self, tesseract_cmd: str = "") -> None:
        self.tesseract_cmd = tesseract_cmd or "tesseract"

    def extract(self, image_path: Path) -> OCRResult:
        if not image_path.exists():
            raise OCRError(f"Image file not found: {image_path.name}")
        try:
            proc = subprocess.run(
                [self.tesseract_cmd, str(image_path), "stdout", "-l", "eng", "--psm", "3"],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except FileNotFoundError as exc:
            raise OCRError(
                "Tesseract executable not found. Install Tesseract or set TEXTBOOK_OCR_BACKEND=rapidocr."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise OCRError(f"Tesseract timed out on {image_path.name}.") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or "").strip() or "unknown error"
            raise OCRError(f"Tesseract failed on {image_path.name}: {detail}")

        text = (proc.stdout or "").strip()
        warning = None if text else "No readable text detected on this page."
        return OCRResult(text=text, backend=self.backend_name, warning=warning)


def extract_pdf_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Extract text page-by-page from a text-based PDF (1-based page numbers)."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise OCRError("pypdf is not installed. Run: pip install pypdf") from exc

    try:
        reader = PdfReader(str(pdf_path))
        pages: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            raw = page.extract_text() or ""
            pages.append((idx, raw))
        return pages
    except Exception as exc:
        raise OCRError(f"Failed to read PDF {pdf_path.name}: {exc}") from exc


def build_ocr_service(config: TextbookConfig) -> OCRService:
    """Create the configured OCR service."""
    backend = config.ocr_backend
    if backend == "rapidocr":
        return RapidOCRService(use_word_split=config.ocr_word_split)
    if backend == "tesseract":
        return TesseractOCRService(tesseract_cmd=config.tesseract_cmd)
    raise OCRError(f"Unsupported OCR backend '{backend}'. Choose 'rapidocr' or 'tesseract'.")
