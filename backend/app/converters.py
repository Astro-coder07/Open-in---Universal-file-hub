import html as _html
import zipfile
from io import BytesIO
import fitz  # PyMuPDF
from docx import Document
import markdown as md_lib
from bs4 import BeautifulSoup
import html2text
from PIL import Image, ImageOps, ImageSequence

from .graph import find_conversion_path
from . import document_fidelity as fidelity
from .image_utils import composite_on_white, has_transparency, open_oriented_image
from .pdf_validation import open_pdf_checked
from .text_utils import decode_text


def _pdf_to_txt(data: bytes) -> bytes:
    with open_pdf_checked(data) as doc:
        pages = [fidelity.pdf_page_text(page) for page in doc]
    text = "\n\n".join(pages)
    return text.encode("utf-8")


def _pdf_to_md(data: bytes) -> bytes:
    return fidelity.pdf_to_markdown(data)


def _pdf_to_docx(data: bytes) -> bytes:
    return fidelity.pdf_to_docx(data)


def _pdf_to_png(data: bytes) -> bytes:
    with open_pdf_checked(data) as pdf:
        if len(pdf) == 0:
            raise ValueError("PDF has no pages")
        pix = pdf[0].get_pixmap(dpi=150)
        return pix.tobytes("png")


def _pdf_to_zip(data: bytes) -> bytes:
    """Export every page of a PDF as PNG images inside a ZIP archive."""
    buf = BytesIO()
    with open_pdf_checked(data) as pdf:
        if len(pdf) == 0:
            raise ValueError("PDF has no pages")
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, page in enumerate(pdf, 1):
                pix = page.get_pixmap(dpi=150)
                zf.writestr(f"page_{i:03d}.png", pix.tobytes("png"))
    return buf.getvalue()


def _docx_to_txt(data: bytes) -> bytes:
    return fidelity.docx_to_text(data)


def _docx_to_md(data: bytes) -> bytes:
    return _html_to_md(fidelity.docx_to_html(data))


def _docx_to_html(data: bytes) -> bytes:
    return fidelity.docx_to_html(data)


def _docx_to_pdf(
    data: bytes,
    warning_callback=None,
    processing_started_callback=None,
) -> bytes:
    return fidelity.docx_to_pdf(
        data,
        _PDF_CSS,
        warning_callback=warning_callback,
        processing_started_callback=processing_started_callback,
    )


def _md_to_html(data: bytes) -> bytes:
    html_body = md_lib.markdown(decode_text(data), extensions=["tables", "fenced_code"])
    full_html = f"<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>{html_body}</body></html>"
    return full_html.encode("utf-8")


def _md_to_txt(data: bytes) -> bytes:
    html = md_lib.markdown(decode_text(data))
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text("\n").encode("utf-8")


def _md_to_docx(data: bytes) -> bytes:
    return fidelity.html_to_docx(_md_to_html(data))


def _md_to_pdf(data: bytes) -> bytes:
    return _html_to_pdf(_md_to_html(data))


def _html_to_md(data: bytes) -> bytes:
    h = html2text.HTML2Text()
    h.ignore_links = False
    return h.handle(decode_text(data)).encode("utf-8")


def _html_to_txt(data: bytes) -> bytes:
    soup = BeautifulSoup(decode_text(data), "html.parser")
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
    return _html_str_to_pdf(decode_text(data))


def _txt_to_md(data: bytes) -> bytes:
    return decode_text(data).encode("utf-8")


def _txt_to_html(data: bytes) -> bytes:
    text = decode_text(data)
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'></head><body><pre>{escaped}</pre></body></html>".encode("utf-8")


def _txt_to_docx(data: bytes) -> bytes:
    doc = Document()
    for para in decode_text(data).split("\n\n"):
        doc.add_paragraph(para)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _txt_to_pdf(data: bytes) -> bytes:
    text = decode_text(data)
    paras = []
    for para in text.split("\n\n"):
        safe = _html.escape(para).replace("\n", "<br>")
        paras.append(f"<p>{safe}</p>")
    return _html_str_to_pdf("<html><body>" + "".join(paras) + "</body></html>")


def _image_to_image(data: bytes, target_fmt: str) -> bytes:
    if target_fmt == "webp":
        with Image.open(BytesIO(data)) as source:
            if getattr(source, "is_animated", False) and source.n_frames > 1:
                frames = []
                durations = []
                for frame in ImageSequence.Iterator(source):
                    durations.append(frame.info.get("duration", source.info.get("duration", 100)))
                    frame = ImageOps.exif_transpose(frame.copy())
                    frame = frame.convert("RGBA" if has_transparency(frame) else "RGB")
                    frames.append(frame.copy())
                buf = BytesIO()
                frames[0].save(
                    buf,
                    format="WEBP",
                    save_all=True,
                    append_images=frames[1:],
                    duration=durations,
                    loop=source.info.get("loop", 0),
                    quality=80,
                    method=6,
                )
                return buf.getvalue()

    img = open_oriented_image(data)
    buf = BytesIO()
    pil_fmt = "JPEG" if target_fmt in ("jpg", "jpeg") else target_fmt.upper()
    if pil_fmt == "JPEG":
        img = composite_on_white(img) if has_transparency(img) else img.convert("RGB")
    elif pil_fmt == "WEBP":
        img = img.convert("RGBA" if has_transparency(img) else "RGB")
    img.save(buf, format=pil_fmt)
    return buf.getvalue()


def _image_to_pdf(data: bytes) -> bytes:
    img = open_oriented_image(data)
    img = composite_on_white(img) if has_transparency(img) else img.convert("RGB")
    buf = BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


_DIRECT_CONVERTERS = {
    ("pdf", "txt"): _pdf_to_txt,
    ("pdf", "md"): _pdf_to_md,
    ("pdf", "docx"): _pdf_to_docx,
    ("pdf", "html"): lambda d: fidelity.docx_to_html(fidelity.pdf_to_docx(d)),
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
    ("html", "docx"): fidelity.html_to_docx,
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


def convert_file(
    data: bytes,
    src_type: str,
    dst_type: str,
    *,
    warning_callback=None,
    processing_started_callback=None,
) -> bytes:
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
        if step == ("docx", "pdf"):
            current_data = fn(
                current_data,
                warning_callback=warning_callback,
                processing_started_callback=processing_started_callback,
            )
        else:
            current_data = fn(current_data)
    return current_data
