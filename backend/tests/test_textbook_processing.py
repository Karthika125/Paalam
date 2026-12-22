"""Offline unit tests for OCR helpers, text cleaning, headings, captions, and chunking."""

import numpy as np

from app.textbook.ocr import group_ocr_boxes_to_text, split_line_into_word_crops
from app.textbook.processing import (
    clean_ocr_text,
    is_figure_caption,
    is_heading,
    is_running_header_or_page_number,
    segment_page_text,
    split_long_text,
)


def test_clean_ocr_text_removes_noise_and_repairs_hyphenation():
    raw = (
        "8.5. 1 Cell Membrane\r\n"
        "|||\r\n"
        "The cell mem-\n"
        "brane is selec-\n"
        "tively permeable   to some molecules.This is vital.\n"
        "~\n"
        "\n\n\n"
        "A\n\n"
        "It is composed mainly of lipids and proteins (Figure8.4).\x00\u200b\n"
    )
    cleaned = clean_ocr_text(raw)
    assert "|||" not in cleaned
    assert "~" not in cleaned
    assert "\x00" not in cleaned
    assert "8.5.1 Cell Membrane" in cleaned
    assert "cell membrane is selectively permeable to some molecules. This is vital." in cleaned
    assert "(Figure 8.4)" in cleaned
    # Single-character label preserved
    assert "\n\nA\n\n" in cleaned
    assert "\n\n\n" not in cleaned


def test_clean_ocr_text_preserves_scientific_terminology():
    raw = (
        "Cell Membrane contains Phospholipid, Hydrophobic tails, Hydrophilic heads, "
        "Cholesterol, Mitochondria, Ribosome, ATP, ATPase, mRNA, rRNA, tRNA, DNA, RNA, "
        "NADPH, CO2, 80S, F0-F1, 1.5 μm, pH 7.4, and RBC."
    )
    cleaned = clean_ocr_text(raw)
    assert cleaned == raw


def test_is_heading_and_header_detection():
    assert is_heading("8.5.1 Cell Membrane") is True
    assert is_heading("8.5 Cell Organelles") is True
    assert is_heading("Endoplasmic Reticulum") is True
    # Protect acronyms and body sentences missing trailing period
    assert is_heading("ATP") is False
    assert is_heading("DNA") is False
    assert is_heading("RNA") is False
    assert is_heading("Mitochondria Are Power Houses") is False
    assert is_heading("The cell membrane is selectively permeable to molecules.") is False
    assert is_heading("8 CELL: THE UNIT OF LIFE") is False
    assert is_heading("Figure 8.4 Fluid mosaic model of plasma membrane") is False

    # Running headers and printed page numbers
    assert is_running_header_or_page_number("93", block_index=0, total_blocks=5) is True
    assert is_running_header_or_page_number("CELL: THE UNIT OF LIFE", block_index=0, total_blocks=5) is True
    assert is_running_header_or_page_number("CELL:THEUNITOFLIFE 93", chapter_title="Cell: The Unit of Life", block_index=0, total_blocks=5) is True
    assert is_running_header_or_page_number("8.5.1 Cell Membrane", chapter_title="Cell: The Unit of Life", block_index=1, total_blocks=5) is False


def test_figure_caption_detection():
    assert is_figure_caption("Figure 8.4 Fluid mosaic model of plasma membrane") is True
    assert is_figure_caption("Fig. 8.5 Endoplasmic reticulum") is True
    assert is_figure_caption("Cholesterol Figure 8.4 Fluid mosaic model of plasma membrane") is True
    assert is_figure_caption("This ensures the tail is protected from water (Figure 8.4).") is False


def test_segment_page_text_separates_headers_headings_labels_and_captions():
    raw = (
        "CELL: THE UNIT OF LIFE\n\n"
        "93\n\n"
        "Let us now look at individual cell organelles.\n\n"
        "8.5.1 Cell Membrane\n\n"
        "The cell membrane is composed of lipids\n"
        "that are arranged in a bilayer.\n\n"
        "Peripheral\nSugar\nProtein\n\n"
        "Cholesterol\n\n"
        "Figure 8.4 Fluid mosaic model of plasma membrane"
    )
    cleaned, paragraphs, chunks, next_idx, final_heading = segment_page_text(
        chapter_id="cell-unit-of-life",
        page=12,
        raw_text=raw,
        start_paragraph_index=1,
        chapter_title="Cell: The Unit of Life",
    )
    assert "bilayer." in cleaned
    assert final_heading == "8.5.1 Cell Membrane"
    assert next_idx == 9
    types_by_id = {p.paragraph_id: p.block_type for p in paragraphs}
    assert types_by_id["p1"] == "header"
    assert types_by_id["p2"] == "header"
    assert types_by_id["p3"] == "paragraph"
    assert types_by_id["p4"] == "heading"
    assert types_by_id["p5"] == "paragraph"
    assert types_by_id["p6"] == "diagram_label"
    assert types_by_id["p7"] == "diagram_label"
    assert types_by_id["p8"] == "figure_caption"

    # Indexed chunks exclude running header & diagram labels, while preserving body + caption
    chunk_types = [c.block_type for c in chunks]
    assert "header" not in chunk_types
    assert "paragraph" in chunk_types
    assert "figure_caption" in chunk_types
    assert all(c.heading != "CELL: THE UNIT OF LIFE" for c in chunks)
    # Body paragraph under 8.5.1 carries correct section heading
    p5_chunk = next(c for c in chunks if c.paragraph_id == "p5")
    assert p5_chunk.heading == "8.5.1 Cell Membrane"


def test_segment_page_text_carries_heading_across_pages():
    _, _, _, next_idx, final_heading = segment_page_text(
        chapter_id="cell-unit-of-life",
        page=12,
        raw_text="8.5.1 Cell Membrane\n\nMembrane lipids form a bilayer.\n\n8.5.4 Mitochondria",
        start_paragraph_index=1,
    )
    assert final_heading == "8.5.4 Mitochondria"
    _, paras_p13, chunks_p13, _, _ = segment_page_text(
        chapter_id="cell-unit-of-life",
        page=13,
        raw_text="Mitochondria are the sites of aerobic respiration.",
        start_paragraph_index=next_idx,
        initial_heading=final_heading,
    )
    assert paras_p13[0].heading == "8.5.4 Mitochondria"
    assert chunks_p13[0].heading == "8.5.4 Mitochondria"


def test_split_long_text_chunks_within_limit_including_nospace_token():
    long_paragraph = " ".join(
        [
            "The plasma membrane is selectively permeable and regulates transport of molecules across the cell boundary.",
            "In addition to phospholipids, the membrane also contains cholesterol and membrane proteins.",
            "Integral proteins are partially or totally buried in the membrane bilayer structure.",
            "Peripheral proteins lie on the surface of the membrane and provide structural support.",
            "According to the fluid mosaic model, the quasi-fluid nature of lipid enables lateral movement of proteins.",
        ]
    )
    pieces = split_long_text(long_paragraph, max_chars=200, overlap_chars=40)
    assert len(pieces) >= 3
    assert all(len(piece) <= 200 for piece in pieces)
    assert "selectively permeable" in pieces[0]
    assert "fluid mosaic model" in pieces[-1]

    # Single unbroken token longer than max_chars still respects limit
    merged = "x" * 520
    hard_pieces = split_long_text(merged, max_chars=200, overlap_chars=40)
    assert all(len(p) <= 200 for p in hard_pieces)
    assert "".join(hard_pieces) == merged


def test_group_ocr_boxes_to_text_preserves_lines_and_paragraph_breaks():
    items = [
        ([[10, 10], [180, 10], [180, 30], [10, 30]], "8.5.1 Cell", 0.99),
        ([[190, 10], [320, 10], [320, 30], [190, 30]], "Membrane", 0.98),
        ([[10, 38], [300, 38], [300, 58], [10, 58]], "The membrane is thin.", 0.97),
        ([[10, 105], [350, 105], [350, 125], [10, 125]], "It controls transport.", 0.96),
    ]
    text = group_ocr_boxes_to_text(items)
    assert text == "8.5.1 Cell Membrane\n\nThe membrane is thin.\n\nIt controls transport."


def test_split_line_into_word_crops_splits_on_real_whitespace_gap():
    # Synthetic white line containing 3 dark black word blocks separated by wide gaps
    img = np.full((36, 260, 3), 255, dtype=np.uint8)
    img[8:28, 12:24] = 0
    img[8:28, 28:40] = 0
    img[8:28, 70:82] = 0
    img[8:28, 86:98] = 0
    img[8:28, 130:170] = 0
    crops = split_line_into_word_crops(img)
    assert len(crops) == 3
