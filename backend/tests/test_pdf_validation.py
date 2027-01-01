import fitz
import pytest

from app.pdf_validation import (
    DAMAGED_PDF_MESSAGE,
    PDFOpenError,
    open_pdf_checked,
)


def _sample_pdf():
    with fitz.open() as document:
        page = document.new_page()
        page.insert_text((50, 50), "Recovered PDF")
        return document.tobytes()


def _wrong_startxref(data):
    start = data.rfind(b"startxref\n") + len(b"startxref\n")
    end = data.find(b"\n", start)
    offset = int(data[start:end])
    return data[:start] + str(offset + 17).encode("ascii") + data[end:]


@pytest.mark.parametrize(
    "data",
    [
        b"\n\n" + _sample_pdf(),
        _wrong_startxref(_sample_pdf()),
    ],
)
def test_recoverable_pdf_repairs_are_accepted_if_pages_load(data):
    with open_pdf_checked(data) as document:
        assert document.page_count == 1
        assert "Recovered PDF" in document.load_page(0).get_text()


def test_unopenable_pdf_uses_standard_damaged_message():
    with pytest.raises(PDFOpenError, match=f"^{DAMAGED_PDF_MESSAGE}$"):
        open_pdf_checked(b"%PDF-1.7\nbroken")


def test_zero_page_pdf_uses_standard_damaged_message():
    empty_pdf = bytearray(b"%PDF-1.4\n")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n",
    ]
    offsets = []
    for obj in objects:
        offsets.append(len(empty_pdf))
        empty_pdf.extend(obj)
    xref_offset = len(empty_pdf)
    empty_pdf.extend(b"xref\n0 3\n0000000000 65535 f \n")
    for offset in offsets:
        empty_pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    empty_pdf.extend(
        f"trailer\n<< /Size 3 /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )

    with pytest.raises(PDFOpenError, match=f"^{DAMAGED_PDF_MESSAGE}$"):
        open_pdf_checked(bytes(empty_pdf))
