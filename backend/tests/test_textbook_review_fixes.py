"""Regression tests for the code review fixes in the textbook module."""

import threading
import time
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pypdf import PdfWriter

from app.textbook.config import TextbookConfig
from app.textbook.ocr import OCRResult
from app.textbook.processing import clean_ocr_text, is_running_header_or_page_number, segment_page_text
from app.textbook.service import TextbookService
from tests.test_textbook_api import FakeOCRService, _make_client, _make_png_bytes


def _pdf_bytes(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


# --- cleaning ----------------------------------------------------------------------


def test_cleaning_does_not_join_numbers_across_sentences():
    assert "1665. 13 years later" in clean_ocr_text("Hooke observed cells in 1665. 13 years later he wrote.")
    assert "pH 7. 5 ml" in clean_ocr_text("Keep it at pH 7. 5 ml of buffer is added.")
    assert clean_ocr_text("7. 5 ml of buffer is added.") == "7. 5 ml of buffer is added."
    # Numbered list item followed by a sentence starting with a capital letter.
    assert clean_ocr_text("2. 5 Cells were counted in each sample.") == "2. 5 Cells were counted in each sample."


def test_cleaning_still_repairs_split_heading_numbers():
    assert clean_ocr_text("8. 5 CELL ORGANELLES") == "8.5 CELL ORGANELLES"
    assert clean_ocr_text("8.5. 1 Cell Membrane") == "8.5.1 Cell Membrane"


# --- running headers -----------------------------------------------------------------


def test_section_headings_in_caps_are_not_running_headers():
    assert is_running_header_or_page_number("8.5 CELL ORGANELLES", block_index=0, total_blocks=5) is False
    assert is_running_header_or_page_number("CELL ORGANELLES", block_index=0, total_blocks=5) is False
    # OCR can glue a stray number to the end of the line; a section number still wins.
    assert is_running_header_or_page_number("8.5 CELL ORGANELLES 93", block_index=0, total_blocks=5) is False


def test_body_text_mentioning_the_title_is_kept():
    text = "Biomolecules are found in every living cell."
    assert is_running_header_or_page_number(text, chapter_title="Biomolecules", block_index=3, total_blocks=4) is False


def test_real_running_headers_are_still_detected():
    title = "Biomolecules"
    assert is_running_header_or_page_number("BIOMOLECULES 141", chapter_title=title, block_index=0, total_blocks=5)
    assert is_running_header_or_page_number("141 BIOMOLECULES", chapter_title=title, block_index=4, total_blocks=5)
    assert is_running_header_or_page_number("CELL ORGANELLES 93", block_index=0, total_blocks=5)
    assert is_running_header_or_page_number("8 CELL: THE UNIT OF LIFE", block_index=0, total_blocks=5)


def test_caps_section_heading_at_top_of_page_labels_its_paragraphs():
    raw = "8.5 CELL ORGANELLES\n\nOrganelles are small structures inside the cell that do specific jobs."
    _cleaned, paragraphs, chunks, _next, heading = segment_page_text(
        chapter_id="c", page=1, raw_text=raw, start_paragraph_index=1, initial_heading="8.4 Older Section"
    )
    assert heading == "8.5 CELL ORGANELLES"
    body = [c for c in chunks if "Organelles are small" in c.text]
    assert body and body[0].heading == "8.5 CELL ORGANELLES"


# --- page numbering ----------------------------------------------------------------


def test_pdf_reserves_its_page_range_and_overlaps_are_rejected(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService(default_text="Some text."))
    pdf = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "range-ch", "page": "5"},
        files={"file": ("five.pdf", _pdf_bytes(5), "application/pdf")},
    )
    assert pdf.status_code == 201

    clash = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "range-ch", "page": "6"},
        files={"file": ("img.png", _make_png_bytes(), "image/png")},
    )
    assert clash.status_code == 409
    assert clash.json()["success"] is False

    ok = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "range-ch", "page": "10"},
        files={"file": ("img.png", _make_png_bytes(), "image/png")},
    )
    assert ok.status_code == 201


def test_auto_numbered_page_after_pdf_matches_its_citations(tmp_path):
    ocr = FakeOCRService(default_text="The image page explains ribosomes and protein synthesis.")
    client, _ = _make_client(tmp_path, ocr)
    client.post(
        "/api/textbook/upload",
        data={"chapter_id": "seq-ch"},
        files={"file": ("ten.pdf", _pdf_bytes(10), "application/pdf")},
    )
    image = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "seq-ch"},
        files={"file": ("img.png", _make_png_bytes(), "image/png")},
    )
    assert image.json()["data"]["page"] == 11

    pdf_text = [(i, f"PDF page {i} talks about mitochondria number {i}.") for i in range(1, 11)]
    with patch("app.textbook.service.extract_pdf_pages", return_value=pdf_text):
        assert client.post("/api/textbook/process", json={"chapter_id": "seq-ch"}).status_code == 200

    info = client.get("/api/textbook/seq-ch").json()["data"]
    listed = {p["filename"]: (p["page"], p["page_count"]) for p in info["pages"]}
    assert listed == {"ten.pdf": (1, 10), "img.png": (11, 1)}
    ribosome_pages = {p["page"] for p in info["paragraphs"] if "ribosomes" in p["text"]}
    assert ribosome_pages == {11}


# --- concurrency ---------------------------------------------------------------------


class BlockingOCR:
    backend_name = "blocking_ocr"

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def extract(self, image_path: Path) -> OCRResult:
        self.started.set()
        self.release.wait(timeout=10)
        return OCRResult(text="Cells are the basic unit of life.", backend=self.backend_name)


def _blocking_service(tmp_path):
    cfg = TextbookConfig(data_dir=tmp_path / "data", embedding_backend="local_tfidf", gemini_api_key="")
    ocr = BlockingOCR()
    service = TextbookService(config=cfg, ocr_service=ocr)
    service.upload_page("p1.png", "image/png", _make_png_bytes(), chapter_id="race-ch")
    return service, ocr


def _start_processing(service):
    outcome: dict = {}

    def run():
        try:
            outcome["result"] = service.process_chapter("race-ch")
        except Exception as exc:  # pragma: no cover - surfaced by the asserts
            outcome["error"] = exc

    thread = threading.Thread(target=run)
    thread.start()
    return thread, outcome


def test_upload_during_processing_is_not_blocked_and_not_lost(tmp_path):
    service, ocr = _blocking_service(tmp_path)
    thread, outcome = _start_processing(service)
    try:
        assert ocr.started.wait(timeout=10)
        started = time.monotonic()
        # Processing is stuck in OCR; the upload must still finish straight away.
        service.upload_page("p2.png", "image/png", _make_png_bytes(), chapter_id="race-ch")
        assert time.monotonic() - started < 2
    finally:
        ocr.release.set()
        thread.join(timeout=10)

    assert "error" not in outcome
    assert outcome["result"].status == "uploaded"  # new page waits for the next run
    assert any("during processing" in w for w in outcome["result"].warnings)
    record = service.store.load_chapter("race-ch")
    assert sorted(p.page for p in record.pages) == [1, 2]
    assert record.status == "uploaded"


def test_second_process_of_same_chapter_is_409(tmp_path):
    from app.textbook.service import TextbookServiceError

    service, ocr = _blocking_service(tmp_path)
    thread, outcome = _start_processing(service)
    try:
        assert ocr.started.wait(timeout=10)
        try:
            service.process_chapter("race-ch")
            raise AssertionError("expected 409")
        except TextbookServiceError as exc:
            assert exc.status_code == 409
    finally:
        ocr.release.set()
        thread.join(timeout=10)
    assert outcome["result"].status == "processed"


# --- PDF page counts -----------------------------------------------------------------


def test_unreadable_pdf_is_rejected(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService())
    res = client.post(
        "/api/textbook/upload", files={"file": ("bad.pdf", b"%PDF-1.4 not really", "application/pdf")}
    )
    assert res.status_code == 400
    assert "Could not read" in res.json()["error"]


def test_chapters_saved_before_page_count_get_their_pdf_range_counted(tmp_path):
    import json

    client, cfg = _make_client(tmp_path, FakeOCRService(default_text="text"))
    client.post(
        "/api/textbook/upload",
        data={"chapter_id": "legacy-ch"},
        files={"file": ("ten.pdf", _pdf_bytes(10), "application/pdf")},
    )
    # Simulate a record written before page_count existed.
    path = cfg.data_dir / "chapters" / "legacy-ch.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for page in data["pages"]:
        page.pop("page_count")
    path.write_text(json.dumps(data), encoding="utf-8")

    image = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "legacy-ch"},
        files={"file": ("img.png", _make_png_bytes(), "image/png")},
    )
    assert image.json()["data"]["page"] == 11
    clash = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "legacy-ch", "page": "5"},
        files={"file": ("img2.png", _make_png_bytes(), "image/png")},
    )
    assert clash.status_code == 409


# --- oversized images ----------------------------------------------------------------


def test_too_many_pixels_is_a_clear_400(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService())
    with patch("app.textbook.service.MAX_IMAGE_PIXELS", 1000):
        res = client.post("/api/textbook/upload", files={"file": ("big.png", _make_png_bytes(80, 40), "image/png")})
    assert res.status_code == 400
    assert "too large" in res.json()["error"]


def test_decompression_bomb_is_a_clear_400(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService())
    with patch.object(Image, "MAX_IMAGE_PIXELS", 1000):
        res = client.post("/api/textbook/upload", files={"file": ("bomb.png", _make_png_bytes(80, 40), "image/png")})
    assert res.status_code == 400
    assert res.json()["success"] is False
