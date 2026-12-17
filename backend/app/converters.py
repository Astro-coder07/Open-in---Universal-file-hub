import html as _html
import zipfile
from io import BytesIO
import fitz  # PyMuPDF
from docx import Document
import markdown as md_lib
from bs4 import BeautifulSoup
import html2text
from PIL import Image

from .graph import find_conversion_path


def _pdf_to_txt(data: bytes) -> bytes:
    with fitz.open(stream=data, filetype="pdf") as doc:
        text = "\n\n".join(page.get_text("text") for page in doc)
    return text.encode("utf-8")


def _pdf_to_md(data: bytes) -> bytes:
    with fitz.open(stream=data, filetype="pdf") as doc:
        parts = []
        for i, page in enumerate(doc, 1):
            parts.append(f"## Page {i}\n\n{page.get_text('text').strip()}")
    return "\n\n".join(parts).encode("utf-8")


def _pdf_to_docx(data: bytes) -> bytes:
    doc_out = Document()
    with fitz.open(stream=data, filetype="pdf") as pdf:
        for idx, page in enumerate(pdf):
            if idx > 0:
                doc_out.add_page_break()
            text = page.get_text("text").strip()
            if text:
                for para in text.split("\n\n"):
                    clean = " ".join(line.strip() for line in para.splitlines() if line.strip())
                    if clean:
                        doc_out.add_paragraph(clean)
    buf = BytesIO()
    doc_out.save(buf)
    return buf.getvalue()


def _pdf_to_png(data: bytes) -> bytes:
    with fitz.open(stream=data, filetype="pdf") as pdf:
        if len(pdf) == 0:
            raise ValueError("PDF has no pages")
        pix = pdf[0].get_pixmap(dpi=150)
        return pix.tobytes("png")


def _pdf_to_zip(data: bytes) -> bytes:
    """Export every page of a PDF as PNG images inside a ZIP archive."""
    buf = BytesIO()
    with fitz.open(stream=data, filetype="pdf") as pdf:
        if len(pdf) == 0:
            raise ValueError("PDF has no pages")
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, page in enumerate(pdf, 1):
                pix = page.get_pixmap(dpi=150)
                zf.writestr(f"page_{i:03d}.png", pix.tobytes("png"))
    return buf.getvalue()


def _docx_to_txt(data: bytes) -> bytes:
    doc = Document(BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    return text.encode("utf-8")


def _docx_to_md(data: bytes) -> bytes:
    doc = Document(BytesIO(data))
    lines = []
    for p in doc.paragraphs:
        style = (p.style.name or "").lower()
        if "heading 1" in style:
            lines.append(f"# {p.text}")
        elif "heading 2" in style:
            lines.append(f"## {p.text}")
        elif "heading 3" in style:
            lines.append(f"### {p.text}")
        else:
            lines.append(p.text)
    return "\n\n".join(lines).encode("utf-8")


def _docx_to_html(data: bytes) -> bytes:
    md_bytes = _docx_to_md(data)
    return _md_to_html(md_bytes)


def _docx_to_pdf(data: bytes) -> bytes:
    return _html_to_pdf(_docx_to_html(data))


def _md_to_html(data: bytes) -> bytes:
    html_body = md_lib.markdown(data.decode("utf-8"), extensions=["tables", "fenced_code"])
    full_html = f"<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>{html_body}</body></html>"
    return full_html.encode("utf-8")


def _md_to_txt(data: bytes) -> bytes:
    html = md_lib.markdown(data.decode("utf-8"))
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text("\n").encode("utf-8")


def _md_to_docx(data: bytes) -> bytes:
    doc = Document()
    for line in data.decode("utf-8").splitlines():
        if line.startswith("### "):
            doc.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.strip():
            doc.add_paragraph(line)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _md_to_pdf(data: bytes) -> bytes:
    return _html_to_pdf(_md_to_html(data))


def _html_to_md(data: bytes) -> bytes:
    h = html2text.HTML2Text()
    h.ignore_links = False
    return h.handle(data.decode("utf-8")).encode("utf-8")


def _html_to_txt(data: bytes) -> bytes:
    soup = BeautifulSoup(data.decode("utf-8"), "html.parser")
    return soup.get_text("\n").encode("utf-8")


_PDF_CSS = """
body { font-family: sans-serif; font-size: 11.5pt; line-height: 1.5; color: #111111; }
h1 { font-size: 20pt; margin-bottom: 8px; }
h2 { font-size: 15pt; margin-top: 14px; margin-bottom: 6px; }
h3 { font-size: 13pt; margin-top: 10px; margin-bottom: 4px; }
pre, code { font-family: monospace; font-size: 9.5pt; background: #f4f4f5; padding: 2px 4px; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; }
td, th { border: 1px solid #cccccc; padding: 5px 8px; text-align: left; }
"""


def _html_str_to_pdf(html_str: str) -> bytes:
    buf = BytesIO()
    writer = fitz.DocumentWriter(buf)
    story = fitz.Story(html=html_str, user_css=_PDF_CSS)
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (50, 50, -50, -50)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def _html_to_pdf(data: bytes) -> bytes:
    return _html_str_to_pdf(data.decode("utf-8", errors="replace"))


def _txt_to_md(data: bytes) -> bytes:
    return data


def _txt_to_html(data: bytes) -> bytes:
    text = data.decode("utf-8")
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'></head><body><pre>{escaped}</pre></body></html>".encode("utf-8")


def _txt_to_docx(data: bytes) -> bytes:
    doc = Document()
    for para in data.decode("utf-8").split("\n\n"):
        doc.add_paragraph(para)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _txt_to_pdf(data: bytes) -> bytes:
    text = data.decode("utf-8", errors="replace")
    paras = []
    for para in text.split("\n\n"):
        safe = _html.escape(para).replace("\n", "<br>")
        paras.append(f"<p>{safe}</p>")
    return _html_str_to_pdf("<html><body>" + "".join(paras) + "</body></html>")


def _image_to_image(data: bytes, target_fmt: str) -> bytes:
    img = Image.open(BytesIO(data))
    if target_fmt in ("jpg", "jpeg") and img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    buf = BytesIO()
    pil_fmt = "JPEG" if target_fmt in ("jpg", "jpeg") else target_fmt.upper()
    img.save(buf, format=pil_fmt)
    return buf.getvalue()


def _image_to_pdf(data: bytes) -> bytes:
    img = Image.open(BytesIO(data))
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    buf = BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


_DIRECT_CONVERTERS = {
    ("pdf", "txt"): _pdf_to_txt,
    ("pdf", "md"): _pdf_to_md,
    ("pdf", "docx"): _pdf_to_docx,
    ("pdf", "png"): _pdf_to_png,
    ("pdf", "zip"): _pdf_to_zip,
    ("docx", "txt"): _docx_to_txt,
    ("docx", "md"): _docx_to_md,
    ("docx", "html"): _docx_to_html,
    ("docx", "pdf"): _docx_to_pdf,
    ("md", "html"): _md_to_html,
    ("md", "txt"): _md_to_txt,
    ("md", "docx"): _md_to_docx,
    ("md", "pdf"): _md_to_pdf,
    ("html", "md"): _html_to_md,
    ("html", "txt"): _html_to_txt,
    ("html", "pdf"): _html_to_pdf,
    ("txt", "md"): _txt_to_md,
    ("txt", "html"): _txt_to_html,
    ("txt", "docx"): _txt_to_docx,
    ("txt", "pdf"): _txt_to_pdf,
    ("png", "jpg"): lambda d: _image_to_image(d, "jpg"),
    ("png", "webp"): lambda d: _image_to_image(d, "webp"),
    ("png", "pdf"): _image_to_pdf,
    ("jpg", "png"): lambda d: _image_to_image(d, "png"),
    ("jpg", "webp"): lambda d: _image_to_image(d, "webp"),
    ("jpg", "pdf"): _image_to_pdf,
    ("webp", "png"): lambda d: _image_to_image(d, "png"),
    ("webp", "jpg"): lambda d: _image_to_image(d, "jpg"),
    ("webp", "pdf"): _image_to_pdf,
    ("gif", "png"): lambda d: _image_to_image(d, "png"),
    ("gif", "jpg"): lambda d: _image_to_image(d, "jpg"),
    ("gif", "webp"): lambda d: _image_to_image(d, "webp"),
    ("gif", "pdf"): _image_to_pdf,
}


def convert_file(data: bytes, src_type: str, dst_type: str) -> bytes:
    """Convert file bytes from src_type to dst_type, chaining up to 2 steps if needed."""
    path = find_conversion_path(src_type, dst_type, max_steps=2)
    if not path:
        raise ValueError(f"Unsupported conversion: {src_type} -> {dst_type}")

    current_data = data
    for i in range(len(path) - 1):
        step = (path[i], path[i + 1])
        fn = _DIRECT_CONVERTERS.get(step)
        if not fn:
            raise ValueError(f"Missing converter for step {step[0]} -> {step[1]}")
        current_data = fn(current_data)
    return current_data
