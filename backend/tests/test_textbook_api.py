"""End-to-end API tests for the textbook module (offline, controlled fixtures)."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.textbook.config import TextbookConfig
from app.textbook.ocr import OCRResult
from app.textbook.router import get_textbook_service
from app.textbook.service import TextbookService
from app.textbook.storage import sanitize_filename, validate_chapter_id


SAMPLE_NCERT_PAGE = """CELL: THE UNIT OF LIFE

93

8.5.1 Cell Membrane

The cell membrane is selectively permeable to some molecules present on either side of it. It is composed of lipids that are arranged in a bilayer.

In addition to phospholipids, the membrane also contains cholesterol and proteins. One of the most important functions of the plasma membrane is the transport of molecules across it.

8.5.4 Mitochondria

Mitochondria are the sites of aerobic respiration. They produce cellular energy in the form of ATP, hence they are called power houses of the cell.
"""


class FakeOCRService:
    backend_name = "fake_ocr"

    def __init__(self, text_by_name: dict[str, str] | None = None, default_text: str = "") -> None:
        self.text_by_name = text_by_name or {}
        self.default_text = default_text

    def extract(self, image_path: Path) -> OCRResult:
        for key, val in self.text_by_name.items():
            if key in image_path.name:
                return OCRResult(text=val, backend=self.backend_name)
        warning = None if self.default_text.strip() else "No readable text detected on this page."
        return OCRResult(text=self.default_text, backend=self.backend_name, warning=warning)


def _make_png_bytes(width: int = 80, height: int = 40, color: str = "white") -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes(pages: int) -> bytes:
    """A real PDF with blank pages (upload counts a PDF's pages to reserve its page range)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_client(tmp_path: Path, ocr: FakeOCRService, max_upload_mb: int = 15) -> tuple[TestClient, TextbookConfig]:
    cfg = TextbookConfig(
        data_dir=tmp_path / "data",
        embedding_backend="local_tfidf",
        gemini_api_key="",
        max_upload_mb=max_upload_mb,
    )
    app = create_app()
    app.dependency_overrides[get_textbook_service] = lambda: TextbookService(config=cfg, ocr_service=ocr)
    return TestClient(app), cfg


def _assert_envelope(body: dict, *, success: bool) -> None:
    assert set(body.keys()) == {"success", "data", "error"}
    assert body["success"] is success
    if success:
        assert body["error"] is None
        assert body["data"] is not None
    else:
        assert body["data"] is None
        assert isinstance(body["error"], str) and body["error"]


def test_health_endpoint_envelope():
    client = TestClient(create_app())
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    _assert_envelope(body, success=True)
    assert body["data"]["status"] == "ok"


def test_full_upload_process_retrieve_and_restart_persistence(tmp_path):
    ocr = FakeOCRService(default_text=SAMPLE_NCERT_PAGE)
    client, _cfg = _make_client(tmp_path, ocr)

    upload_res = client.post(
        "/api/textbook/upload",
        data={
            "chapter_id": "cell-unit-of-life",
            "chapter_title": "Cell: The Unit of Life",
            "page": "12",
        },
        files={"file": ("page12.png", _make_png_bytes(), "image/png")},
    )
    assert upload_res.status_code == 201
    upload_body = upload_res.json()
    _assert_envelope(upload_body, success=True)
    assert upload_body["data"]["chapter_id"] == "cell-unit-of-life"
    assert upload_body["data"]["page"] == 12
    assert upload_body["data"]["status"] == "uploaded"

    # Retrieve before process returns clean 400
    pre_res = client.post(
        "/api/textbook/retrieve",
        json={"chapter_id": "cell-unit-of-life", "query": "cell membrane"},
    )
    assert pre_res.status_code == 400
    _assert_envelope(pre_res.json(), success=False)

    proc_res = client.post("/api/textbook/process", json={"chapter_id": "cell-unit-of-life"})
    assert proc_res.status_code == 200
    proc_body = proc_res.json()
    _assert_envelope(proc_body, success=True)
    assert proc_body["data"]["status"] == "processed"
    assert proc_body["data"]["pages_processed"] == 1
    assert proc_body["data"]["pages_failed"] == 0
    assert proc_body["data"]["paragraphs_extracted"] == 7
    assert proc_body["data"]["chunks_indexed"] >= 3
    assert proc_body["data"]["embedding_backend"] == "local_tfidf"

    # Restart simulation
    restarted_client, _ = _make_client(tmp_path, FakeOCRService())
    ret_res = restarted_client.post(
        "/api/textbook/retrieve",
        json={
            "chapter_id": "cell-unit-of-life",
            "query": "Explain the function of the cell membrane",
            "top_k": 2,
        },
    )
    assert ret_res.status_code == 200
    ret_body = ret_res.json()
    _assert_envelope(ret_body, success=True)
    data = ret_body["data"]
    assert data["chapter_id"] == "cell-unit-of-life"
    # Topic must be section heading, NOT chapter header or page number
    assert data["topic"] == "Cell Membrane"
    assert "selectively permeable" in data["content"].lower()
    assert len(data["sources"]) >= 1
    first_source = data["sources"][0]
    assert first_source["page"] == 12
    assert first_source["paragraph_id"].startswith("p")
    assert first_source["text"] in data["content"]

    # Unrelated query returns empty results
    empty_res = restarted_client.post(
        "/api/textbook/retrieve",
        json={
            "chapter_id": "cell-unit-of-life",
            "query": "quadratic equations polynomial roots",
            "top_k": 3,
        },
    )
    assert empty_res.status_code == 200
    empty_body = empty_res.json()
    _assert_envelope(empty_body, success=True)
    assert empty_body["data"]["content"] == ""
    assert empty_body["data"]["sources"] == []

    # Chapter info endpoint
    info_res = restarted_client.get("/api/textbook/cell-unit-of-life")
    assert info_res.status_code == 200
    info_body = info_res.json()
    _assert_envelope(info_body, success=True)
    assert info_body["data"]["status"] == "processed"
    assert info_body["data"]["pages"][0]["page"] == 12
    assert len(info_body["data"]["paragraphs"]) == 7


def test_empty_tfidf_tokens_marks_chapter_empty_not_processed(tmp_path):
    client, cfg = _make_client(tmp_path, FakeOCRService(default_text="8\n\n9"))
    client.post(
        "/api/textbook/upload",
        data={"chapter_id": "tiny-ch", "page": "1"},
        files={"file": ("tiny.png", _make_png_bytes(), "image/png")},
    )
    proc = client.post("/api/textbook/process", json={"chapter_id": "tiny-ch"})
    assert proc.status_code == 200
    body = proc.json()
    _assert_envelope(body, success=True)
    assert body["data"]["status"] == "empty"
    assert body["data"]["chunks_indexed"] == 0
    assert not (cfg.indexes_dir / "tiny-ch" / "index.faiss").exists()

    ret = client.post("/api/textbook/retrieve", json={"chapter_id": "tiny-ch", "query": "8"})
    assert ret.status_code == 200
    assert ret.json()["data"]["sources"] == []


def test_missing_and_corrupted_index_returns_409_envelope(tmp_path):
    client, cfg = _make_client(tmp_path, FakeOCRService(default_text=SAMPLE_NCERT_PAGE))
    client.post(
        "/api/textbook/upload",
        data={"chapter_id": "idx-err-ch", "page": "12"},
        files={"file": ("p12.png", _make_png_bytes(), "image/png")},
    )
    client.post("/api/textbook/process", json={"chapter_id": "idx-err-ch"})

    idx_file = cfg.indexes_dir / "idx-err-ch" / "index.faiss"
    idx_file.unlink()
    r_missing = client.post("/api/textbook/retrieve", json={"chapter_id": "idx-err-ch", "query": "membrane"})
    assert r_missing.status_code == 409
    _assert_envelope(r_missing.json(), success=False)
    assert "reprocess" in r_missing.json()["error"].lower()

    idx_file.write_bytes(b"corrupted-data")
    r_corrupt = client.post("/api/textbook/retrieve", json={"chapter_id": "idx-err-ch", "query": "membrane"})
    assert r_corrupt.status_code == 409
    _assert_envelope(r_corrupt.json(), success=False)


def test_reprocessing_replaces_old_chunks_cleanly(tmp_path):
    ocr_old = FakeOCRService(default_text="Old Topic\n\nRibosomes synthesize cellular proteins.")
    client1, _ = _make_client(tmp_path, ocr_old)
    client1.post(
        "/api/textbook/upload",
        data={"chapter_id": "reproc-ch", "page": "1"},
        files={"file": ("p1.png", _make_png_bytes(), "image/png")},
    )
    client1.post("/api/textbook/process", json={"chapter_id": "reproc-ch"})

    ocr_new = FakeOCRService(default_text="New Topic\n\nLysosomes contain hydrolytic enzymes.")
    client2, _ = _make_client(tmp_path, ocr_new)
    client2.post("/api/textbook/process", json={"chapter_id": "reproc-ch"})

    old_hit = client2.post("/api/textbook/retrieve", json={"chapter_id": "reproc-ch", "query": "ribosomes"})
    new_hit = client2.post("/api/textbook/retrieve", json={"chapter_id": "reproc-ch", "query": "lysosomes"})
    assert old_hit.json()["data"]["sources"] == []
    assert len(new_hit.json()["data"]["sources"]) == 1


def test_multipage_pdf_and_image_pages_do_not_collide(tmp_path):
    ocr = FakeOCRService(default_text="8.5.1 Cell Membrane\n\nImage page describes plasma membrane.")
    client, _ = _make_client(tmp_path, ocr)

    u1 = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "mixed-ch"},
        files={"file": ("img1.png", _make_png_bytes(), "image/png")},
    )
    u2 = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "mixed-ch"},
        files={"file": ("notes.pdf", _make_pdf_bytes(2), "application/pdf")},
    )
    assert u1.json()["data"]["page"] == 1
    assert u2.json()["data"]["page"] == 2
    assert u2.json()["data"]["page_source"] == "pdf_page"

    with patch(
        "app.textbook.service.extract_pdf_pages",
        return_value=[
            (1, "Mitochondria produce ATP energy."),
            (2, "Chloroplasts carry out photosynthesis."),
        ],
    ):
        pr = client.post("/api/textbook/process", json={"chapter_id": "mixed-ch"})
    assert pr.status_code == 200

    info = client.get("/api/textbook/mixed-ch").json()["data"]
    pages_seen = {p["page"] for p in info["paragraphs"]}
    assert pages_seen == {1, 2, 3}


def test_invalid_file_uploads_and_windows_guards(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService(), max_upload_mb=1)

    res_ext = client.post("/api/textbook/upload", files={"file": ("notes.txt", b"not an image", "text/plain")})
    assert res_ext.status_code == 400
    _assert_envelope(res_ext.json(), success=False)

    res_bad_img = client.post("/api/textbook/upload", files={"file": ("corrupt.png", b"bad", "image/png")})
    assert res_bad_img.status_code == 400
    _assert_envelope(res_bad_img.json(), success=False)

    res_empty = client.post("/api/textbook/upload", files={"file": ("blank.png", b"", "image/png")})
    assert res_empty.status_code == 400
    _assert_envelope(res_empty.json(), success=False)

    # Oversized upload rejected with 413
    oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * (1024 * 1024 + 10))
    res_big = client.post("/api/textbook/upload", files={"file": ("big.png", oversized, "image/png")})
    assert res_big.status_code == 413
    _assert_envelope(res_big.json(), success=False)

    # Windows reserved device name & long filename guard
    try:
        validate_chapter_id("con")
        assert False, "Expected ValueError for reserved name"
    except ValueError:
        pass
    assert len(sanitize_filename("a" * 250 + ".png")) <= 96


def test_empty_ocr_output_handled_gracefully_without_fabricating_text(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService(default_text="   \n  "))

    up = client.post(
        "/api/textbook/upload",
        data={"chapter_id": "blank-page-test", "page": "1"},
        files={"file": ("blank.png", _make_png_bytes(), "image/png")},
    )
    assert up.status_code == 201

    proc = client.post("/api/textbook/process", json={"chapter_id": "blank-page-test"})
    assert proc.status_code == 200
    body = proc.json()
    _assert_envelope(body, success=True)
    assert body["data"]["status"] == "empty"
    assert body["data"]["pages_empty"] == 1
    assert body["data"]["pages_failed"] == 0
    assert body["data"]["paragraphs_extracted"] == 0
    assert body["data"]["chunks_indexed"] == 0
    assert len(body["data"]["warnings"]) >= 1


def test_unknown_chapter_and_validation_errors_use_envelope(tmp_path):
    client, _ = _make_client(tmp_path, FakeOCRService())

    for res in [
        client.get("/api/textbook/does-not-exist"),
        client.post("/api/textbook/process", json={"chapter_id": "does-not-exist"}),
        client.post("/api/textbook/retrieve", json={"chapter_id": "does-not-exist", "query": "ATP"}),
    ]:
        assert res.status_code == 404
        _assert_envelope(res.json(), success=False)

    bad_req = client.post("/api/textbook/retrieve", json={"chapter_id": "cell-unit-of-life"})
    assert bad_req.status_code == 422
    _assert_envelope(bad_req.json(), success=False)


def test_retrieval_is_scoped_to_requested_chapter(tmp_path):
    ocr = FakeOCRService(
        text_by_name={
            "bio.png": "Cell Membrane\n\nThe plasma membrane controls transport of ions.",
            "phy.png": "Newton Laws\n\nForce equals mass multiplied by acceleration.",
        }
    )
    client, _ = _make_client(tmp_path, ocr)

    client.post(
        "/api/textbook/upload",
        data={"chapter_id": "biology-ch8", "page": "1"},
        files={"file": ("bio.png", _make_png_bytes(), "image/png")},
    )
    client.post("/api/textbook/process", json={"chapter_id": "biology-ch8"})

    client.post(
        "/api/textbook/upload",
        data={"chapter_id": "physics-ch5", "page": "1"},
        files={"file": ("phy.png", _make_png_bytes(), "image/png")},
    )
    client.post("/api/textbook/process", json={"chapter_id": "physics-ch5"})

    res = client.post(
        "/api/textbook/retrieve",
        json={"chapter_id": "biology-ch8", "query": "Newton force acceleration"},
    )
    assert res.status_code == 200
    body = res.json()
    _assert_envelope(body, success=True)
    assert body["data"]["sources"] == []
    assert body["data"]["content"] == ""
