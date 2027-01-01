import logging
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import fitz
import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Inches
from PIL import Image, ImageDraw, ImageFont

from app import document_fidelity as fidelity
from app.config import settings
from app.converters import convert_file
from app.pdf_tools import images_to_pdf


def _libreoffice_executable():
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office and os.name == "nt":
        candidate = Path("C:/Program Files/LibreOffice/program/soffice.exe")
        if candidate.is_file():
            office = str(candidate)
    return office


def _sample_layout_docx():
    source = Document()
    section = source.sections[0]
    section.header.paragraphs[0].text = "Header text"
    section.footer.paragraphs[0].text = "Footer text"
    source.add_heading("Layout test", level=1)
    paragraph = source.add_paragraph("A justified paragraph for layout testing.")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    source.add_paragraph("Bullet list item", style="List Bullet")
    source.add_paragraph("Numbered list item", style="List Number")
    tabbed = source.add_paragraph()
    tabbed.paragraph_format.tab_stops.add_tab_stop(Inches(3), WD_TAB_ALIGNMENT.LEFT)
    tabbed.add_run("Left column\tRight column")
    source.add_paragraph("Currency ₹500 and Hindi हिंदी पाठ")

    table = source.add_table(rows=2, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Merged row content"
    table.cell(1, 0).text = "First cell"
    table.cell(1, 1).text = "Second cell"

    image = BytesIO()
    Image.new("RGB", (64, 32), "navy").save(image, format="PNG")
    picture = source.add_paragraph()
    picture.alignment = WD_ALIGN_PARAGRAPH.CENTER
    picture.add_run().add_picture(BytesIO(image.getvalue()), width=Inches(1))

    source.add_page_break()
    source.add_paragraph("Second page")
    output = BytesIO()
    source.save(output)
    return output.getvalue()


def sample_pdf():
    with fitz.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        title = "Project Overview"
        x = (600 - fitz.get_text_length(title, fontname="hebo", fontsize=24)) / 2
        page.insert_text((x, 75), title, fontsize=24, fontname="hebo", color=(.2, .3, .6))
        page.insert_text((60, 125), "This paragraph uses a smaller font.", fontsize=11, fontname="tiro")
        page.insert_text((60, 155), "An italic note.", fontsize=11, fontname="tiit")
        return pdf.tobytes()


def sample_list_pdf():
    with fitz.open() as pdf:
        for index in range(2):
            page = pdf.new_page(width=600, height=800)
            page.insert_text((60, 35), "Repeated running header", fontsize=9)
            page.insert_text((60, 760), "Repeated footer", fontsize=9)
            page.insert_text((60, 120), "- Bullet item", fontsize=12)
            page.insert_textbox(
                fitz.Rect(60, 140, 400, 220),
                "4. Numbered item\n5. Next numbered item\na) First letter item\nb) Second letter item",
                fontsize=12,
            )
            page.insert_text((60, 180), f"Body page {index + 1}", fontsize=12)
        return pdf.tobytes()


def sample_scanned_pdf():
    image = Image.new("RGB", (900, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.text((50, 90), "OCR TEST 12345", fill="black", font=ImageFont.load_default(size=48))
    encoded = BytesIO()
    image.save(encoded, format="PNG")
    with fitz.open() as pdf:
        page = pdf.new_page(width=900, height=300)
        page.insert_image(page.rect, stream=encoded.getvalue())
        return pdf.tobytes()


def _transparent_png():
    image = Image.new("RGBA", (64, 64), (255, 0, 0, 0))
    image.paste((0, 0, 255, 255), (32, 0, 64, 64))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _rendered_pixel(pdf_bytes, x, y):
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        pixmap = pdf[0].get_pixmap(dpi=72, colorspace=fitz.csRGB, alpha=False)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        return image.getpixel((x, y))


def test_pdf_to_word_preserves_typography():
    doc = Document(BytesIO(convert_file(sample_pdf(), "pdf", "docx")))
    title = next(p for p in doc.paragraphs if "Project Overview" in p.text)
    assert title.style.name == "Heading 1"
    assert title.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert title.runs[0].bold
    assert title.runs[0].font.size.pt == 24
    body = next(p for p in doc.paragraphs if "smaller font" in p.text)
    assert body.runs[0].font.name == "Times New Roman"
    note = next(p for p in doc.paragraphs if "italic note" in p.text)
    assert note.runs[0].italic


def test_html_and_markdown_to_word_keep_structure():
    html = b'<h1 style="text-align:center">Title</h1><p>A <strong>bold</strong> word.</p><table><tr><td>Cell</td></tr></table>'
    doc = Document(BytesIO(convert_file(html, "html", "docx")))
    assert doc.paragraphs[0].style.name == "Heading 1"
    assert doc.paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert any(r.bold for r in doc.paragraphs[1].runs)
    assert doc.tables[0].cell(0, 0).text == "Cell"
    md = Document(BytesIO(convert_file(b"# Title\n\nA **bold** word.", "md", "docx")))
    assert md.paragraphs[0].style.name == "Heading 1"
    assert any(r.bold for r in md.paragraphs[1].runs)


def test_word_to_pdf_and_html():
    source = Document()
    source.add_heading("Report title", level=1)
    source.add_paragraph("A paragraph with a ").add_run("bold phrase").bold = True
    buf = BytesIO()
    source.save(buf)
    html = convert_file(buf.getvalue(), "docx", "html").decode()
    assert "<h1>" in html and "<strong>bold phrase</strong>" in html
    rendered = convert_file(buf.getvalue(), "docx", "pdf")
    with fitz.open(stream=rendered, filetype="pdf") as pdf:
        assert "Report title" in pdf[0].get_text()


def test_embedded_image_survives_document_conversion():
    image = BytesIO()
    Image.new("RGB", (80, 40), "navy").save(image, "PNG")
    with fitz.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        page.insert_text((60, 60), "Illustrated report", fontsize=16)
        page.insert_image(fitz.Rect(60, 90, 220, 170), stream=image.getvalue())
        original = pdf.tobytes()
    word = convert_file(original, "pdf", "docx")
    assert len(Document(BytesIO(word)).inline_shapes) == 1
    result = convert_file(word, "docx", "pdf")
    with fitz.open(stream=result, filetype="pdf") as pdf:
        assert any(page.get_images() for page in pdf)


def test_transparent_png_uses_white_for_jpg_and_pdf():
    source = _transparent_png()
    jpg = convert_file(source, "png", "jpg")
    with Image.open(BytesIO(jpg)) as image:
        assert min(image.convert("RGB").getpixel((5, 5))) >= 245
        blue = image.convert("RGB").getpixel((50, 50))
        assert blue[2] > 220 and blue[0] < 30

    pillow_pdf = convert_file(source, "png", "pdf")
    images_pdf = images_to_pdf([source])
    for pdf in (pillow_pdf, images_pdf):
        assert min(_rendered_pixel(pdf, 5, 5)) >= 245
        blue = _rendered_pixel(pdf, 50, 50)
        assert blue[2] > 220 and blue[0] < 30


def test_image_conversions_apply_exif_orientation():
    image = Image.new("RGB", (32, 64), "navy")
    exif = Image.Exif()
    exif[274] = 6
    source = BytesIO()
    image.save(source, format="JPEG", exif=exif)

    converted = convert_file(source.getvalue(), "jpg", "png")
    with Image.open(BytesIO(converted)) as result:
        assert result.size == (64, 32)
    for pdf_bytes in (
        convert_file(source.getvalue(), "jpg", "pdf"),
        images_to_pdf([source.getvalue()]),
    ):
        with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
            assert pdf[0].rect.width > pdf[0].rect.height


def test_animated_gif_to_webp_keeps_all_frames():
    frames = [Image.new("RGB", (48, 48), "red"), Image.new("RGB", (48, 48), "blue")]
    source = BytesIO()
    frames[0].save(
        source,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=[100, 250],
        loop=0,
    )

    converted = convert_file(source.getvalue(), "gif", "webp")
    with Image.open(BytesIO(converted)) as result:
        assert result.n_frames == 2
        result.seek(0)
        assert result.convert("RGB").getpixel((24, 24))[0] > 200
        result.seek(1)
        assert result.convert("RGB").getpixel((24, 24))[2] > 200


def test_pdf_markdown_keeps_heading():
    markdown = convert_file(sample_pdf(), "pdf", "md").decode()
    assert "# Project Overview" in markdown
    assert "smaller font" in markdown


def test_pdf_lists_and_repeated_marginals_keep_structure():
    source = sample_list_pdf()
    word = Document(BytesIO(convert_file(source, "pdf", "docx")))
    paragraphs = {paragraph.text.strip(): paragraph for paragraph in word.paragraphs if paragraph.text.strip()}
    assert paragraphs["Bullet item"].style.name == "List Bullet"
    for text in (
        "4. Numbered item",
        "5. Next numbered item",
        "a) First letter item",
        "b) Second letter item",
    ):
        assert paragraphs[text].style.name == "Normal"
    assert "Repeated running header" in word.sections[0].header.paragraphs[0].text
    assert "Repeated footer" in word.sections[0].footer.paragraphs[0].text
    assert "Repeated running header" not in paragraphs
    assert "Repeated footer" not in paragraphs
    markdown = convert_file(source, "pdf", "md").decode()
    assert "- Bullet item" in markdown
    assert "4. Numbered item" in markdown
    assert "5. Next numbered item" in markdown
    assert "a) First letter item" in markdown
    assert "b) Second letter item" in markdown
    assert markdown.count("Repeated running header") == 2
    assert markdown.count("Repeated footer") == 2


def test_pdf_markdown_keeps_repeated_table_headings():
    with fitz.open() as pdf:
        for index in range(2):
            page = pdf.new_page(width=600, height=800)
            page.insert_text((60, 35), "Product Qty", fontsize=9)
            page.insert_text((60, 80), f"Notebook {index + 1}", fontsize=11)
        source = pdf.tobytes()

    markdown = fidelity.pdf_to_markdown(source).decode("utf-8")

    assert markdown.count("Product Qty") == 2


def test_pdf_text_deduplicates_overlaid_fake_bold_text():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=200)
        page.insert_text(
            (50, 90),
            "SHADOW TITLE",
            fontname="hebo",
            fontsize=18,
            color=(0.5, 0.5, 0.5),
        )
        page.insert_text(
            (50.5, 90.5),
            "SHADOW TITLE",
            fontname="hebo",
            fontsize=18,
            color=(0, 0, 0),
        )
        source = pdf.tobytes()

    with fitz.open(stream=source, filetype="pdf") as pdf:
        assert fidelity.pdf_page_text(pdf[0]).strip() == "SHADOW TITLE"


def test_pdf_text_keeps_narrow_columns_in_column_order():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=600)
        for y, text in ((70, "Left narrow 1"), (100, "Left narrow 2"), (130, "Left narrow 3")):
            page.insert_text((25, y), text, fontsize=11)
        for y, text in ((70, "Right narrow 1"), (100, "Right narrow 2"), (130, "Right narrow 3")):
            page.insert_text((220, y), text, fontsize=11)
        source = pdf.tobytes()

    with fitz.open(stream=source, filetype="pdf") as pdf:
        assert fidelity.pdf_page_text(pdf[0]).splitlines() == [
            "Left narrow 1",
            "Left narrow 2",
            "Left narrow 3",
            "Right narrow 1",
            "Right narrow 2",
            "Right narrow 3",
        ]


def test_pdf_docx_keeps_invoice_labels_and_values_on_their_rows():
    with fitz.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        page.insert_text((40, 80), "Invoice Total:", fontsize=12)
        page.insert_text((430, 80), "$1,234.56", fontsize=12)
        page.insert_text((40, 110), "Tax:", fontsize=12)
        page.insert_text((430, 110), "$123.45", fontsize=12)
        source = pdf.tobytes()

    converted = Document(BytesIO(fidelity.pdf_to_docx(source)))
    assert [paragraph.text for paragraph in converted.paragraphs if paragraph.text] == [
        "Invoice Total: $1,234.56",
        "Tax: $123.45",
    ]


def test_pdf_conversions_keep_odd_even_headers_and_footers_in_content():
    with fitz.open() as pdf:
        for index in range(4):
            page = pdf.new_page(width=600, height=800)
            page.insert_text(
                (50, 40),
                "Odd header" if index % 2 == 0 else "Even header",
                fontsize=10,
            )
            page.insert_text((50, 100), f"Body page {index + 1}", fontsize=12)
            page.insert_text(
                (50, 760),
                "Odd footer" if index % 2 == 0 else "Even footer",
                fontsize=10,
            )
        source = pdf.tobytes()

    markdown = fidelity.pdf_to_markdown(source).decode("utf-8")
    converted = Document(BytesIO(fidelity.pdf_to_docx(source)))
    body = "\n".join(paragraph.text for paragraph in converted.paragraphs)
    for text in ("Odd header", "Even header", "Odd footer", "Even footer"):
        assert text in markdown
        assert text in body


@pytest.mark.skipif(
    not _libreoffice_executable(),
    reason="LibreOffice PDF producer is installed in the production Docker image",
)
def test_pdf_conversions_preserve_arabic_and_urdu_reading_order():
    source_doc = Document()
    source_doc.add_paragraph("فاتورة: إجمالي المبلغ ١٢٣٤٫٥٦")
    source_doc.add_paragraph("قيمة الفاتورة ۱۲۳۴٫۵۶")
    source_bytes = BytesIO()
    source_doc.save(source_bytes)
    pdf_bytes = fidelity.docx_to_pdf(source_bytes.getvalue(), "")

    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        page_text = fidelity.pdf_page_text(pdf[0])
    assert page_text.index("فاتورة") < page_text.index("٦٥٫٤٣٢١")
    assert "قيمة الفاتورة" in page_text
    assert "۱۲۳۴٫۵۶" in page_text

    markdown = fidelity.pdf_to_markdown(pdf_bytes).decode("utf-8")
    converted = Document(BytesIO(fidelity.pdf_to_docx(pdf_bytes)))
    converted_text = "\n".join(paragraph.text for paragraph in converted.paragraphs)
    assert markdown.index("فاتورة") < markdown.index("٦٥٫٤٣٢١")
    assert converted_text.index("فاتورة") < converted_text.index("٦٥٫٤٣٢١")
    assert "۱۲۳۴٫۵۶" in markdown and "۱۲۳۴٫۵۶" in converted_text


@pytest.mark.parametrize(
    ("source_type", "source"),
    [
        ("txt", "नमस्ते 世界 ₹500"),
        ("md", "# नमस्ते\n\n世界 ₹500"),
        ("html", "<html><body><p>नमस्ते 世界 ₹500</p></body></html>"),
    ],
)
@pytest.mark.skipif(
    not _libreoffice_executable(),
    reason="LibreOffice PDF producer is installed in the production Docker image",
)
def test_generated_text_pdfs_are_compact_and_keep_unicode(source_type, source):
    pdf_bytes = convert_file(source.encode("utf-8"), source_type, "pdf")

    assert len(pdf_bytes) < 1024 * 1024
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        text = "\n".join(page.get_text() for page in pdf)
    assert "नमस्ते" in text
    assert "世界" in text
    assert "₹500" in text


@pytest.mark.skipif(
    not _libreoffice_executable(),
    reason="LibreOffice PDF producer is installed in the production Docker image",
)
def test_generated_docx_pdf_is_compact_and_keeps_unicode():
    source = Document()
    source.add_paragraph("नमस्ते 世界 ₹500")
    source_bytes = BytesIO()
    source.save(source_bytes)

    pdf_bytes = fidelity.docx_to_pdf(source_bytes.getvalue(), "")

    assert len(pdf_bytes) < 1024 * 1024
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        text = "\n".join(page.get_text() for page in pdf)
    assert "नमस्ते" in text
    assert "世界" in text
    assert "₹500" in text


def test_private_use_bullet_and_unicode_script_runs_are_preserved():
    line = {"spans": [{"text": "\uf0b7 Private bullet item"}]}
    assert fidelity._pdf_line_text(line) == "• Private bullet item"
    assert fidelity._list_item_prefix(fidelity._pdf_line_text(line)) == ("List Bullet", 2, "•")

    doc = Document()
    paragraph = doc.add_paragraph()
    fidelity._span_run(
        paragraph,
        {"text": "₹500 हिंदी पाठ", "size": 12, "flags": 0, "font": "Noto Sans Devanagari", "color": 0},
    )
    run = paragraph.runs[0]
    assert run.text == "₹500 हिंदी पाठ"
    assert run._element.rPr.rFonts.get(qn("w:cs")) == "Noto Sans Devanagari"


def test_same_baseline_bullet_glyph_and_text_become_a_list_paragraph(monkeypatch):
    marker_line = _rawdict_fragment("\uf0b7", 60, 141, "Symbol")
    text_line = _rawdict_fragment("Bullet list item", 72, 140, "Arial")
    blocks = [
        {
            "type": 0,
            "bbox": [60, 130, 170, 152],
            "lines": [marker_line, text_line],
        }
    ]
    normalized = fidelity._normalize_rawdict_blocks(blocks)
    monkeypatch.setattr(fidelity, "_page_blocks", lambda _page: normalized)
    with fitz.open() as pdf:
        pdf.new_page(width=400, height=200)
        converted = fidelity.pdf_to_docx(pdf.tobytes())

    paragraphs = [paragraph for paragraph in Document(BytesIO(converted)).paragraphs if paragraph.text]
    assert len(paragraphs) == 1
    assert paragraphs[0].text == "Bullet list item"
    assert paragraphs[0].style.name == "List Bullet"


def _rawdict_fragment(text, x, baseline, font, *, width=None, span_bbox=None):
    cursor = x
    chars = []
    for char in text:
        char_width = width or (4 if char.isspace() else 7 if ord(char) > 0x300 else 6)
        chars.append(
            {
                "c": char,
                "origin": (cursor, baseline),
                "bbox": [cursor, baseline - 9, cursor + char_width, baseline + 2],
            }
        )
        cursor += char_width
    return {
        "bbox": span_bbox or [x, baseline - 9, cursor, baseline + 2],
        "spans": [
            {
                "font": font,
                "size": 12,
                "flags": 0,
                "color": 0,
                "chars": chars,
            }
        ],
    }


def test_fallback_font_characters_are_merged_by_baseline_for_docx_md_and_txt(
    monkeypatch,
):
    base_fragment = _rawdict_fragment(
        "Currency 500 and Hindi ",
        72,
        140,
        "Arial",
        span_bbox=[72, 131, 300, 142],
    )
    base_chars = base_fragment["spans"][0]["chars"]
    delta = 143 - base_chars[len("Currency ")]["origin"][0]
    for char in base_chars[len("Currency "):]:
        char["origin"] = (char["origin"][0] + delta, char["origin"][1])
        box = char["bbox"]
        char["bbox"] = [box[0] + delta, box[1], box[2] + delta, box[3]]
    fragments = [
        base_fragment,
        _rawdict_fragment("₹", 135.8, 141, "Noto Sans"),
    ]
    hindi_start = base_chars[-1]["bbox"][2] + 5
    hindi_fragment = _rawdict_fragment(
        "हिंदी", hindi_start, 140, "Noto Sans Devanagari"
    )
    hindi_chars = hindi_fragment["spans"][0]["chars"]
    for mark in hindi_chars[1:3]:
        mark["origin"] = hindi_chars[0]["origin"]
        mark["bbox"] = hindi_chars[0]["bbox"]
    hindi_chars[3]["origin"] = (hindi_start + 7, 140)
    hindi_chars[3]["bbox"] = [hindi_start + 7, 131, hindi_start + 14, 142]
    hindi_chars[4]["origin"] = hindi_chars[3]["origin"]
    hindi_chars[4]["bbox"] = hindi_chars[3]["bbox"]
    fragments.extend(
        [
            hindi_fragment,
            _rawdict_fragment("पाठ", hindi_start + 20, 140, "Noto Sans Devanagari"),
        ]
    )
    assert fragments[0]["bbox"][0] < 135.8 < fragments[0]["bbox"][2]
    assert fragments[1]["spans"][0]["chars"][0]["origin"][1] == 141
    raw_block = {"type": 0, "bbox": [72, 131, 300, 142], "lines": fragments}
    normalized = fidelity._normalize_rawdict_blocks([raw_block])
    assert len(normalized[0]["lines"]) == 1
    expected = "Currency ₹500 and Hindi हिंदी पाठ"
    assert fidelity._pdf_line_text(normalized[0]["lines"][0]) == expected

    monkeypatch.setattr(fidelity, "_page_blocks", lambda _page: normalized)
    with fitz.open() as pdf:
        pdf.new_page(width=400, height=200)
        source = pdf.tobytes()
        converted = fidelity.pdf_to_docx(source)
        assert expected in "\n".join(
            paragraph.text for paragraph in Document(BytesIO(converted)).paragraphs
        )
        assert expected in fidelity.pdf_to_markdown(source).decode("utf-8")
        assert expected in convert_file(source, "pdf", "txt").decode("utf-8")


def test_baseline_merging_keeps_columns_and_table_cells_separate():
    left = _rawdict_fragment("Left", 50, 50, "Arial")
    right = _rawdict_fragment("Right", 250, 50, "Arial")
    columns = fidelity._normalize_rawdict_blocks(
        [{"type": 0, "bbox": [50, 41, 300, 52], "lines": [left, right]}]
    )
    assert [fidelity._pdf_line_text(line) for line in columns[0]["lines"]] == ["Left", "Right"]

    first_cell = _rawdict_fragment("A", 55, 50, "Arial")
    second_cell = _rawdict_fragment("B", 63, 50, "Arial")
    cells = [fitz.Rect(50, 40, 62, 60), fitz.Rect(62, 40, 100, 60)]
    table = fidelity._normalize_rawdict_blocks(
        [{"type": 0, "bbox": [50, 41, 74, 52], "lines": [first_cell, second_cell]}],
        cells,
    )
    assert [fidelity._pdf_line_text(line) for line in table[0]["lines"]] == ["A", "B"]


def test_numbered_lists_need_whitespace_and_two_sequential_items():
    lines = [
        {"spans": [{"text": text}]}
        for text in (
            "1. First number",
            "2. Second number",
            "a) First letter",
            "b) Second letter",
            "i. First roman numeral",
            "ii. Second roman numeral",
        )
    ]

    prefixes = fidelity._list_item_prefixes(lines)

    assert [prefix[0] if prefix else None for prefix in prefixes] == ["List Number"] * 6
    assert [prefix[2] for prefix in prefixes] == ["1.", "2.", "a)", "b)", "i.", "ii."]


@pytest.mark.parametrize(
    "lines",
    [
        ["-no space", "-still no space"],
        ["*no space", "*still no space"],
        ["+no space", "+still no space"],
        ["•no space", "•still no space"],
        ["1.no space", "2.no space"],
        ["a)no space", "b)no space"],
        ["1. isolated", "3. skipped"],
        ["a) isolated"],
    ],
)
def test_unrecognized_list_markers_are_not_classified_or_stripped(lines):
    pdf_lines = [{"spans": [{"text": line}]} for line in lines]

    assert fidelity._list_item_prefixes(pdf_lines) == [None] * len(lines)


def test_pdf_markdown_keeps_unrecognized_numbered_prefixes():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=200)
        page.insert_textbox(
            fitz.Rect(30, 30, 370, 150),
            "1. Isolated number\n3. Skipped number",
            fontsize=12,
        )
        source = pdf.tobytes()

    markdown = fidelity.pdf_to_markdown(source).decode("utf-8")

    assert "1. Isolated number" in markdown
    assert "3. Skipped number" in markdown


def test_docx_number_sequence_survives_wrapped_continuation_lines(monkeypatch):
    def line(text, bbox):
        return {
            "bbox": bbox,
            "spans": [{"text": text, "size": 12, "flags": 0, "font": "Helvetica", "color": 0}],
        }

    block = {
        "type": 0,
        "bbox": [50, 40, 260, 82],
        "lines": [
            line("1. First long item", [50, 40, 220, 52]),
            line("wrapped continuation", [75, 55, 240, 67]),
            line("2. Next item", [50, 70, 180, 82]),
        ],
    }
    monkeypatch.setattr(fidelity, "_page_blocks", lambda _page: [block])
    with fitz.open() as pdf:
        pdf.new_page(width=400, height=200)
        converted = fidelity.pdf_to_docx(pdf.tobytes())

    paragraphs = [paragraph.text for paragraph in Document(BytesIO(converted)).paragraphs]
    assert paragraphs == ["1. First long item wrapped continuation", "2. Next item"]


def test_pdf_to_docx_preserves_unicode_from_libreoffice_pdf():
    if not _libreoffice_executable():
        pytest.skip("LibreOffice PDF producer is installed in the production Docker image")

    pdf_bytes = fidelity.docx_to_pdf(_sample_layout_docx(), "")
    converted = Document(BytesIO(fidelity.pdf_to_docx(pdf_bytes)))
    body = "\n".join(paragraph.text for paragraph in converted.paragraphs)
    assert "₹500" in body
    assert "हिंदी पाठ" in body
    assert any("Bullet list item" in paragraph.text for paragraph in converted.paragraphs)
    assert any(
        paragraph.style.name == "List Bullet" and "Bullet list item" in paragraph.text
        for paragraph in converted.paragraphs
    )
    assert "Header text" in converted.sections[0].header.paragraphs[0].text
    assert "Footer text" in converted.sections[0].footer.paragraphs[0].text


def test_pdf_to_txt_uses_ocr_text_blocks(monkeypatch):
    source = sample_scanned_pdf()
    ocr_block = {
        "type": 0,
        "lines": [{"spans": [{"text": "OCR TEST 12345"}]}],
    }
    monkeypatch.setattr(fidelity, "_page_blocks", lambda _page: [ocr_block])

    text = convert_file(source, "pdf", "txt").decode("utf-8")
    assert text == "OCR TEST 12345"


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is installed in the production Docker image")
@pytest.mark.parametrize("converter", [fidelity.pdf_to_docx, fidelity.pdf_to_markdown])
def test_pdf_converters_extract_ocr_blocks_once_per_page(monkeypatch, converter):
    with fitz.open(stream=sample_scanned_pdf(), filetype="pdf") as scanned, fitz.open() as pdf:
        pdf.insert_pdf(scanned)
        pdf.insert_pdf(scanned)
        source = pdf.tobytes()

    calls = {}
    original_page_blocks = fidelity._page_blocks

    def counted_page_blocks(page):
        calls[page.number] = calls.get(page.number, 0) + 1
        return original_page_blocks(page)

    monkeypatch.setattr(fidelity, "_page_blocks", counted_page_blocks)

    converter(source)

    assert calls == {0: 1, 1: 1}


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is installed in the production Docker image")
def test_scanned_pdf_to_docx_keeps_ocr_text_and_original_image():
    converted = Document(BytesIO(convert_file(sample_scanned_pdf(), "pdf", "docx")))
    text = "\n".join(paragraph.text for paragraph in converted.paragraphs)
    assert "OCR TEST 12345" in text
    assert len(converted.inline_shapes) == 1


def test_word_text_includes_tables():
    doc = Document()
    doc.add_paragraph("Before")
    doc.add_table(rows=1, cols=2).cell(0, 1).text = "Table value"
    doc.add_paragraph("After")
    source = BytesIO()
    doc.save(source)
    text = convert_file(source.getvalue(), "docx", "txt").decode()
    assert text.index("Before") < text.index("Table value") < text.index("After")


def test_docx_pdf_fallback_warns_layout_may_differ(monkeypatch, caplog):
    monkeypatch.setattr(fidelity.shutil, "which", lambda _: None)
    monkeypatch.setattr(fidelity, "os", type("PosixOS", (), {"name": "posix"})())
    warnings = []

    with caplog.at_level(logging.WARNING, logger=fidelity.__name__):
        rendered = fidelity.docx_to_pdf(
            _sample_layout_docx(),
            "",
            warning_callback=warnings.append,
        )

    assert warnings == [fidelity.FALLBACK_LAYOUT_WARNING]
    assert fidelity.FALLBACK_LAYOUT_WARNING in caplog.text
    with fitz.open(stream=rendered, filetype="pdf") as pdf:
        assert len(pdf) >= 1


def test_libreoffice_conversion_is_serialized(monkeypatch):
    monkeypatch.setattr(fidelity.shutil, "which", lambda _: "soffice")
    state_lock = threading.Lock()
    active = 0
    max_active = 0
    rendered_pdf = sample_pdf()

    def fake_run(command, **_kwargs):
        nonlocal active, max_active
        with state_lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        Path(command[-1]).with_suffix(".pdf").write_bytes(rendered_pdf)
        with state_lock:
            active -= 1
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(fidelity.subprocess, "run", fake_run)
    document = _sample_layout_docx()
    with ThreadPoolExecutor(max_workers=2) as pool:
        outputs = list(pool.map(lambda _: fidelity.docx_to_pdf(document, ""), range(2)))

    assert max_active == 1
    for output in outputs:
        with fitz.open(stream=output, filetype="pdf") as actual:
            assert actual[0].get_text("text").splitlines() == [
                "Project Overview",
                "This paragraph uses a smaller font.",
                "An italic note.",
            ]


def test_docx_pdf_preserves_layout_with_libreoffice():
    office = _libreoffice_executable()
    if not office:
        pytest.skip("LibreOffice is installed in the production Docker image, not this environment")

    assert settings.job_timeout_seconds > fidelity.LIBREOFFICE_TIMEOUT_SECONDS
    rendered = fidelity.docx_to_pdf(_sample_layout_docx(), "")
    with fitz.open(stream=rendered, filetype="pdf") as pdf:
        text = "\n".join(fidelity.pdf_page_text(page) for page in pdf)
        assert "Header text" in text
        assert "Footer text" in text
        assert "Bullet list item" in text
        assert "Numbered list item" in text
        assert "₹500" in text
        assert "हिंदी पाठ" in text
        assert text.count("Merged row content") == 1
        assert "Second page" in text

        first_page = pdf[0]
        left = first_page.search_for("Left column")
        right = first_page.search_for("Right column")
        assert left and right and right[0].x0 > left[0].x0
        image_rects = [
            rect
            for image in first_page.get_images(full=True)
            for rect in first_page.get_image_rects(image[0])
        ]
        assert image_rects
        assert abs(image_rects[0].x0 + image_rects[0].x1 - first_page.rect.width) < 20
        assert any(marker in text for marker in ("•", "·", "●"))
