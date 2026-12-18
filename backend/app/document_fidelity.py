"""Layout-aware document conversion using PyMuPDF and python-docx."""
import base64
import html
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from io import BytesIO
from pathlib import Path
from statistics import median

import fitz
from bs4 import BeautifulSoup, NavigableString, Tag
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image


def _body_size(pdf):
    sizes = Counter()
    for page in pdf:
        for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    sizes[round(span["size"] * 2) / 2] += len(span["text"].strip())
    return sizes.most_common(1)[0][0] if sizes else 11


def _heading(size, body, bold=False, length=0):
    if size >= body * 1.55:
        return 1
    if size >= body * 1.28:
        return 2
    if size >= body * 1.12 or (bold and 0 < length < 65):
        return 3
    return 0


def _font_name(name):
    name = re.sub(r"^[A-Z]{6}\+", "", name or "Calibri")
    name = re.sub(r"(?i)[,-]?(bolditalic|boldoblique|bold|italic|oblique|regular|roman|psmt|mt)$", "", name)
    name = name.replace("PS", "")
    known = {"timesnewroman": "Times New Roman", "times": "Times New Roman",
             "arial": "Arial", "helvetica": "Arial", "couriernew": "Courier New",
             "courier": "Courier New", "calibri": "Calibri"}
    return known.get(name.lower().replace(" ", ""), name or "Calibri")


def _span_run(paragraph, span):
    run = paragraph.add_run(span["text"])
    flags = span.get("flags", 0)
    name = span.get("font", "")
    run.bold = bool(flags & 16) or "bold" in name.lower()
    run.italic = bool(flags & 2) or "italic" in name.lower() or "oblique" in name.lower()
    run.font.name = _font_name(name)
    run.font.size = Pt(max(5, min(72, span["size"])))
    color = span.get("color", 0)
    run.font.color.rgb = RGBColor((color >> 16) & 255, (color >> 8) & 255, color & 255)
    return run


def _alignment(rect, page_width, left, right):
    center = (rect.x0 + rect.x1) / 2
    if rect.width < (right - left) * .92 and abs(center - page_width / 2) < 12:
        return WD_ALIGN_PARAGRAPH.CENTER
    if abs(rect.x1 - right) < 9 and rect.x0 > left + 20:
        return WD_ALIGN_PARAGRAPH.RIGHT
    return WD_ALIGN_PARAGRAPH.LEFT


def _page_bounds(blocks, width):
    rects = [fitz.Rect(b["bbox"]) for b in blocks if b.get("type") == 0
             and any(s["text"].strip() for line in b.get("lines", []) for s in line["spans"])]
    if not rects:
        return width * .08, width * .92
    left = max(0, min(r.x0 for r in rects))
    right = min(width, max(r.x1 for r in rects))
    return left, right


def _png_bytes(data):
    try:
        with Image.open(BytesIO(data)) as image:
            out = BytesIO()
            image.convert("RGBA").save(out, "PNG")
            return out.getvalue()
    except (ValueError, OSError):
        return None


def _reading_order(elements, width):
    """Read clearly separated columns top-to-bottom, with full-width blocks between them."""
    ordered = sorted(elements, key=lambda e: (e[0].y0, e[0].x0))
    left = [e for e in ordered if e[0].x1 < width * .49]
    right = [e for e in ordered if e[0].x0 > width * .51]
    if len(left) < 2 or len(right) < 2:
        return ordered
    if min(max(e[0].y1 for e in left), max(e[0].y1 for e in right)) - max(
        min(e[0].y0 for e in left), min(e[0].y0 for e in right)
    ) < 20:
        return ordered
    middle = [e for e in ordered if e[0].x0 <= width * .51 and e[0].x1 >= width * .49]
    result, remaining = [], list(ordered)
    for separator in middle:
        before = [e for e in remaining if e is not separator and e[0].y1 <= separator[0].y0]
        result.extend(sorted(before, key=lambda e: (e[0].x0 >= width / 2, e[0].y0, e[0].x0)))
        result.append(separator)
        remaining = [e for e in remaining if e is not separator and e not in before]
    result.extend(sorted(remaining, key=lambda e: (e[0].x0 >= width / 2, e[0].y0, e[0].x0)))
    return result


def _page_blocks(page):
    blocks = page.get_text("dict", sort=True)["blocks"]
    if any(b.get("type") == 1 for b in blocks) and not any(
        b.get("type") == 0 and b.get("lines") for b in blocks
    ):
        try:
            ocr = page.get_textpage_ocr(language="eng", dpi=150, full=True)
            recovered = page.get_text("dict", textpage=ocr, flags=fitz.TEXTFLAGS_TEXT)["blocks"]
            if recovered:
                return recovered
        except (RuntimeError, ValueError):
            pass
    return blocks


def pdf_to_docx(data):
    output = Document()
    with fitz.open(stream=data, filetype="pdf") as pdf:
        if not len(pdf):
            raise ValueError("PDF has no pages.")
        body = _body_size(pdf)
        first = pdf[0]
        section = output.sections[0]
        section.page_width, section.page_height = Pt(first.rect.width), Pt(first.rect.height)
        first_blocks = first.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
        left, right = _page_bounds(first_blocks, first.rect.width)
        section.left_margin = Pt(max(24, min(100, left)))
        section.right_margin = Pt(max(24, min(100, first.rect.width - right)))
        section.top_margin = Pt(36)
        section.bottom_margin = Pt(36)
        normal = output.styles["Normal"]
        normal.font.name = "Calibri"
        normal.font.size = Pt(body)
        normal.paragraph_format.space_after = Pt(5)
        for index, page in enumerate(pdf):
            if index:
                if abs(section.page_width.pt - page.rect.width) > 1 or abs(section.page_height.pt - page.rect.height) > 1:
                    section = output.add_section(WD_SECTION.NEW_PAGE)
                    section.page_width, section.page_height = Pt(page.rect.width), Pt(page.rect.height)
                else:
                    output.add_page_break()
            blocks = _page_blocks(page)
            left, right = _page_bounds(blocks, page.rect.width)
            tables = []
            try:
                if page.get_drawings():
                    tables = [(fitz.Rect(t.bbox), t.extract()) for t in page.find_tables().tables]
            except (ValueError, RuntimeError, AttributeError):
                pass
            elements = [(fitz.Rect(b["bbox"]), "block", b) for b in blocks]
            elements += [(rect, "table", rows) for rect, rows in tables if rows]
            elements = _reading_order(elements, page.rect.width)
            for rect, kind, item in elements:
                if kind == "table":
                    cols = max(len(row) for row in item)
                    if not cols:
                        continue
                    table = output.add_table(rows=len(item), cols=cols)
                    table.style = "Table Grid"
                    for ri, row in enumerate(item):
                        for ci, value in enumerate(row):
                            table.cell(ri, ci).text = value or ""
                    continue
                if any((rect & t).get_area() / max(rect.get_area(), 1) > .55 for t, _ in tables):
                    continue
                if item.get("type") == 1:
                    image = _png_bytes(item["image"])
                    if image:
                        width = min(rect.width, section.page_width.pt - section.left_margin.pt - section.right_margin.pt)
                        if width > 0:
                            output.add_picture(BytesIO(image), width=Pt(width))
                    continue
                lines = item.get("lines", [])
                spans = [s for line in lines for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = " ".join(s["text"] for s in spans)
                size = max(s["size"] for s in spans)
                bold = sum(len(s["text"]) for s in spans if s.get("flags", 0) & 16) >= .8 * sum(len(s["text"]) for s in spans)
                level = _heading(size, body, bold, len(text))
                para = output.add_paragraph(style=f"Heading {level}" if level else None)
                para.alignment = _alignment(rect, page.rect.width, left, right)
                if not level and len(lines) >= 3:
                    full = sum(abs(line["bbox"][2] - right) < 8 for line in lines[:-1])
                    if full >= len(lines) - 2 and abs(rect.x0 - left) < 8:
                        para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                para.paragraph_format.space_before = Pt(0)
                para.paragraph_format.space_after = Pt(5 if not level else 8)
                previous = ""
                for line in lines:
                    line_spans = line["spans"]
                    current = "".join(s["text"] for s in line_spans)
                    if previous and current and not previous.endswith((" ", "-")) and not current.startswith(" "):
                        para.add_run(" ")
                    for span in line_spans:
                        _span_run(para, span)
                    previous = current
    out = BytesIO()
    output.save(out)
    return out.getvalue()


def pdf_to_markdown(data):
    pages = []
    with fitz.open(stream=data, filetype="pdf") as pdf:
        body = _body_size(pdf)
        for page in pdf:
            parts = []
            tables = []
            try:
                if page.get_drawings():
                    tables = [(fitz.Rect(t.bbox), t.extract()) for t in page.find_tables().tables]
            except (ValueError, RuntimeError, AttributeError):
                pass
            elements = [(fitz.Rect(b["bbox"]), "block", b) for b in _page_blocks(page)]
            elements += [(rect, "table", rows) for rect, rows in tables if rows]
            for rect, kind, block in _reading_order(elements, page.rect.width):
                if kind == "table":
                    columns = max(map(len, block))
                    if columns:
                        rows = [[str(cell or "").replace("|", "\\|").replace("\n", " ")
                                 for cell in row] + [""] * (columns - len(row)) for row in block]
                        lines = ["| " + " | ".join(row) + " |" for row in rows]
                        lines.insert(1, "| " + " | ".join(["---"] * columns) + " |")
                        parts.append("\n".join(lines))
                    continue
                if any((rect & t).get_area() / max(rect.get_area(), 1) > .55 for t, _ in tables):
                    continue
                lines = block.get("lines", [])
                spans = [s for line in lines for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                level = _heading(max(s["size"] for s in spans), body,
                                 any(s.get("flags", 0) & 16 for s in spans), sum(len(s["text"]) for s in spans))
                formatted = []
                for line in lines:
                    chunks = []
                    for span in line["spans"]:
                        text = span["text"]
                        if not text.strip():
                            chunks.append(text)
                            continue
                        flags = span.get("flags", 0)
                        marker = ("**" if flags & 16 else "") + ("*" if flags & 2 else "")
                        if marker and not level:
                            leading = text[:len(text) - len(text.lstrip())]
                            trailing = text[len(text.rstrip()):]
                            chunks.append(leading + marker + text.strip() + marker + trailing)
                        else:
                            chunks.append(text)
                    formatted.append("".join(chunks).strip())
                value = " ".join(formatted).strip()
                parts.append(("#" * level + " " if level else "") + value)
            pages.append("\n\n".join(parts))
    return "\n\n---\n\n".join(pages).encode("utf-8")


def _css_values(node):
    result = {}
    for part in (node.get("style", "") if isinstance(node, Tag) else "").split(";"):
        if ":" in part:
            key, value = part.split(":", 1)
            result[key.strip().lower()] = value.strip()
    return result


def _apply_inline(paragraph, node, style=None):
    style = dict(style or {})
    if isinstance(node, NavigableString):
        if not str(node):
            return
        run = paragraph.add_run(str(node))
        if "bold" in style:
            run.bold = style["bold"]
        if "italic" in style:
            run.italic = style["italic"]
        if "underline" in style:
            run.underline = style["underline"]
        if style.get("strike"):
            run.font.strike = True
        if style.get("font"):
            run.font.name = style["font"].split(",")[0].strip(" '!\"")
        size = re.fullmatch(r"([\d.]+)(pt|px|em)", style.get("size", ""))
        if size:
            value = float(size[1]) * {"pt": 1, "px": .75, "em": 11}[size[2]]
            run.font.size = Pt(max(5, min(72, value)))
        color = style.get("color", "").lstrip("#")
        if re.fullmatch(r"[0-9a-fA-F]{6}", color):
            run.font.color.rgb = RGBColor.from_string(color)
        return
    if not isinstance(node, Tag):
        return
    css = _css_values(node)
    tag = node.name.lower()
    if tag == "br":
        paragraph.add_run().add_break()
        return
    if tag == "img":
        src = node.get("src", "")
        if src.startswith("data:image/") and ";base64," in src:
            try:
                raw = base64.b64decode(src.split(",", 1)[1], validate=True)
                paragraph.add_run().add_picture(BytesIO(raw), width=Inches(4))
            except (ValueError, OSError):
                pass
        return
    style.update({k: v for k, v in {
        "font": css.get("font-family"), "size": css.get("font-size"), "color": css.get("color")
    }.items() if v})
    if tag in ("b", "strong") or css.get("font-weight") in ("bold", "700"):
        style["bold"] = True
    if tag in ("i", "em") or css.get("font-style") == "italic":
        style["italic"] = True
    if tag == "u" or css.get("text-decoration") == "underline":
        style["underline"] = True
    if tag in ("s", "del", "strike"):
        style["strike"] = True
    if tag in ("code", "pre"):
        style["font"] = "Courier New"
    for child in node.children:
        _apply_inline(paragraph, child, style)


def html_to_docx(data):
    soup = BeautifulSoup(data.decode("utf-8", errors="replace"), "html.parser")
    doc = Document()
    alignments = {"center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT,
                  "justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "left": WD_ALIGN_PARAGRAPH.LEFT}
    block_tags = {"p", "div", "section", "article", "blockquote", "pre", "li", "ul", "ol",
                  "table", "h1", "h2", "h3", "h4", "h5", "h6"}

    def blocks(parent, container, list_style=None):
        pending = []
        def flush():
            if pending and any(str(n).strip() for n in pending):
                p = container.add_paragraph()
                for n in pending:
                    _apply_inline(p, n)
            pending.clear()
        for node in parent.children:
            if not isinstance(node, Tag) or node.name.lower() not in block_tags:
                if not isinstance(node, Tag) or node.name not in ("head", "style", "script", "title"):
                    pending.append(node)
                continue
            flush()
            tag = node.name.lower()
            if tag == "table":
                rows = node.find_all("tr", recursive=True)
                cells = [r.find_all(["td", "th"], recursive=False) for r in rows]
                if cells and max(map(len, cells)):
                    table = container.add_table(rows=len(cells), cols=max(map(len, cells)))
                    table.style = "Table Grid"
                    for ri, row in enumerate(cells):
                        for ci, cell in enumerate(row):
                            p = table.cell(ri, ci).paragraphs[0]
                            _apply_inline(p, cell)
                continue
            if tag in ("ul", "ol"):
                blocks(node, container, "List Bullet" if tag == "ul" else "List Number")
                continue
            if tag in ("div", "section", "article", "blockquote") and node.find(list(block_tags), recursive=False):
                blocks(node, container, list_style)
                continue
            level = int(tag[1]) if re.fullmatch(r"h[1-6]", tag) else 0
            p = container.add_paragraph(style=f"Heading {level}" if level else list_style if tag == "li" else None)
            align = _css_values(node).get("text-align", node.get("align", ""))
            if align in alignments:
                p.alignment = alignments[align]
            _apply_inline(p, node)
        flush()
    blocks(soup.body or soup, doc)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def _run_html(run, part):
    text = html.escape(run.text).replace("\n", "<br>").replace("\t", "&#9;")
    for blip in run._r.xpath(".//a:blip"):
        rid = blip.get(qn("r:embed"))
        if rid and rid in part.related_parts:
            image = part.related_parts[rid]
            encoded = base64.b64encode(image.blob).decode("ascii")
            text += f'<img src="data:{image.content_type};base64,{encoded}">'
    if run.bold:
        text = "<strong>" + text + "</strong>"
    if run.italic:
        text = "<em>" + text + "</em>"
    if run.underline:
        text = "<u>" + text + "</u>"
    styles = []
    if run.font.name:
        styles.append("font-family:" + html.escape(run.font.name, quote=True))
    if run.font.size:
        styles.append(f"font-size:{run.font.size.pt:g}pt")
    if run.font.color.rgb:
        styles.append("color:#" + str(run.font.color.rgb))
    return f'<span style="{";".join(styles)}">{text}</span>' if styles else text


def docx_to_html(data):
    doc = Document(BytesIO(data))
    alignments = {WD_ALIGN_PARAGRAPH.CENTER: "center", WD_ALIGN_PARAGRAPH.RIGHT: "right",
                  WD_ALIGN_PARAGRAPH.JUSTIFY: "justify"}
    def paragraph_html(p):
        name = (p.style.name or "").lower()
        match = re.search(r"heading\s*([1-6])", name)
        tag = "h" + match[1] if match else "p"
        align = alignments.get(p.alignment)
        attr = f' style="text-align:{align}"' if align else ""
        content = "".join(_run_html(r, doc.part) for r in p.runs)
        return f"<{tag}{attr}>{content or '<br>'}</{tag}>"
    parts = []
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            parts.append(paragraph_html(Paragraph(child, doc)))
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                rows.append("<tr>" + "".join("<td>" + "".join(paragraph_html(p) for p in cell.paragraphs)
                                             + "</td>" for cell in row.cells) + "</tr>")
            parts.append("<table>" + "".join(rows) + "</table>")
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>" +
            "\n".join(parts) + "</body></html>").encode("utf-8")


def docx_to_text(data):
    doc = Document(BytesIO(data))
    parts = []
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            parts.append(Paragraph(child, doc).text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc)
            parts.extend("\t".join(cell.text for cell in row.cells) for row in table.rows)
    return "\n".join(parts).encode("utf-8")


def docx_to_pdf(data, css):
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office and os.name == "nt":
        candidate = Path("C:/Program Files/LibreOffice/program/soffice.exe")
        if candidate.is_file():
            office = str(candidate)
    if office:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "document.docx"
            source.write_bytes(data)
            profile = (Path(folder) / "profile").as_uri()
            try:
                subprocess.run([office, "-env:UserInstallation=" + profile, "--headless",
                                "--convert-to", "pdf", "--outdir", folder, str(source)],
                               capture_output=True, timeout=90, check=True)
                result = source.with_suffix(".pdf")
                if result.exists():
                    return result.read_bytes()
            except (OSError, subprocess.SubprocessError):
                pass
    doc = Document(BytesIO(data))
    section = doc.sections[0]
    width, height = section.page_width.pt, section.page_height.pt
    rect = fitz.Rect(0, 0, width, height)
    content = fitz.Rect(section.left_margin.pt, section.top_margin.pt,
                        width - section.right_margin.pt, height - section.bottom_margin.pt)
    markup = docx_to_html(data).decode("utf-8")
    archive = fitz.Archive()
    def image_ref(match):
        raw = base64.b64decode(match[2])
        name = "image_" + str(image_ref.count) + "." + match[1].split("/")[-1].replace("jpeg", "jpg")
        image_ref.count += 1
        archive.add(raw, name)
        return 'src="' + name + '"'
    image_ref.count = 0
    markup = re.sub(r'src="data:(image/[a-zA-Z0-9]+);base64,([^"]+)"', image_ref, markup)
    story = fitz.Story(html=markup, user_css=css, archive=archive)
    out = BytesIO()
    writer = fitz.DocumentWriter(out)
    more = True
    while more:
        device = writer.begin_page(rect)
        more, _ = story.place(content)
        story.draw(device)
        writer.end_page()
    writer.close()
    return out.getvalue()
