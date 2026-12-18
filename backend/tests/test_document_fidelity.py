from io import BytesIO

import fitz
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image

from app.converters import convert_file


def sample_pdf():
    with fitz.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        title = "Project Overview"
        x = (600 - fitz.get_text_length(title, fontname="hebo", fontsize=24)) / 2
        page.insert_text((x, 75), title, fontsize=24, fontname="hebo", color=(.2, .3, .6))
        page.insert_text((60, 125), "This paragraph uses a smaller font.", fontsize=11, fontname="tiro")
        page.insert_text((60, 155), "An italic note.", fontsize=11, fontname="tiit")
        return pdf.tobytes()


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


def test_pdf_markdown_keeps_heading():
    markdown = convert_file(sample_pdf(), "pdf", "md").decode()
    assert "# Project Overview" in markdown
    assert "smaller font" in markdown


def test_word_text_includes_tables():
    doc = Document()
    doc.add_paragraph("Before")
    doc.add_table(rows=1, cols=2).cell(0, 1).text = "Table value"
    doc.add_paragraph("After")
    source = BytesIO()
    doc.save(source)
    text = convert_file(source.getvalue(), "docx", "txt").decode()
    assert text.index("Before") < text.index("Table value") < text.index("After")
