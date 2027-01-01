from io import BytesIO

from docx import Document

from app.converters import convert_file
from app.detector import detect_file_type
from app.text_utils import decode_text


def test_legacy_cp1252_txt_is_detected_and_converts_to_unicode():
    original = "Café costs €5 and uses “smart quotes”."
    source = original.encode("cp1252")

    assert detect_file_type(source, "notes.txt") == "txt"
    assert decode_text(source) == original
    html = convert_file(source, "txt", "html").decode("utf-8")
    assert "Café costs €5" in html
    assert "“smart quotes”" in html
    docx = Document(BytesIO(convert_file(source, "txt", "docx")))
    assert docx.paragraphs[0].text == original


def test_utf_bom_text_files_decode_before_legacy_fallback():
    original = "Price ₹500 and readable text"
    cases = (
        (original.encode("utf-8-sig"), "utf8.txt"),
        (original.encode("utf-16"), "utf16.txt"),
    )

    for source, filename in cases:
        assert detect_file_type(source, filename) == "txt"
        assert decode_text(source) == original
        assert "₹500" in convert_file(source, "txt", "html").decode("utf-8")


def test_utf8_character_cut_at_detection_sample_boundary_is_text():
    original = "A" * 4095 + "€ at the sample boundary"
    source = original.encode("utf-8")

    assert detect_file_type(source, "boundary.txt") == "txt"
    assert decode_text(source) == original
    assert "€ at the sample boundary" in convert_file(source, "txt", "html").decode("utf-8")


def test_binary_bytes_are_not_classified_as_text():
    assert detect_file_type(b"\x00\x01\x02\x03binary", "binary.txt") == "unknown"
    assert detect_file_type(bytes(range(1, 32)) * 128, "binary.dat") == "unknown"
