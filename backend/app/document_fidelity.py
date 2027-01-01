"""Layout-aware document conversion using PyMuPDF and python-docx."""
import base64
import html
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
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

from .text_utils import decode_text
from .pdf_validation import open_pdf_checked


logger = logging.getLogger(__name__)
LIBREOFFICE_TIMEOUT_SECONDS = 90
FALLBACK_LAYOUT_WARNING = (
    "LibreOffice was unavailable or failed, so a fallback PDF renderer was used; "
    "document layout may differ from the original."
)
_LIBREOFFICE_LOCK = threading.Lock()


def optimize_generated_pdf(data: bytes) -> bytes:
    with fitz.open(stream=data, filetype="pdf") as doc:
        doc.subset_fonts()
        optimized = doc.tobytes(garbage=4, deflate=True, clean=True)
    return optimized if len(optimized) < len(data) else data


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
    run._element.get_or_add_rPr().rFonts.set(qn("w:cs"), run.font.name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), run.font.name)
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


def _table_cell_rects(page):
    try:
        if not page.get_drawings():
            return []
        tables = page.find_tables().tables
        return [
            fitz.Rect(cell)
            for table in tables
            for cell in table.cells
            if cell
        ]
    except (AttributeError, RuntimeError, ValueError):
        return []


def _char_cell_id(char, cells):
    if not cells:
        return None
    box = fitz.Rect(char["bbox"])
    center = fitz.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
    return next((index for index, cell in enumerate(cells) if cell.contains(center)), None)


def _raw_line_fragments(block, block_index, cells):
    fragments = []
    for line_index, line in enumerate(block.get("lines", [])):
        chars = []
        cell_ids = set()
        size = max((span.get("size", 0) for span in line.get("spans", [])), default=0)
        for span_index, span in enumerate(line.get("spans", [])):
            for char_index, char in enumerate(span.get("chars", [])):
                if not char.get("c") or not char.get("bbox") or not char.get("origin"):
                    continue
                cell_id = _char_cell_id(char, cells)
                cell_ids.add(cell_id)
                chars.append(
                    {
                        "char": char,
                        "span": span,
                        "source_id": (block_index, line_index, span_index),
                        "cell_id": cell_id,
                    }
                )
        if not chars:
            continue
        cell_id = next(iter(cell_ids)) if len(cell_ids) == 1 else frozenset(cell_ids)
        box = fitz.Rect(line["bbox"])
        fragments.append(
            {
                "chars": chars,
                "size": size,
                "dir": tuple(line.get("dir", (1.0, 0.0))),
                "box": box,
                "cell_id": cell_id,
                "index": line_index,
            }
        )
    return fragments


def _fragment_x0(fragment):
    return fragment["chars"][0]["char"]["origin"][0]


def _fragment_y(fragment):
    return fragment["chars"][0]["char"]["origin"][1]


def _fragment_text(fragment):
    return "".join(item["char"].get("c", "") for item in fragment["chars"])


def _is_rtl_fragment(fragment):
    return any(
        unicodedata.bidirectional(item["char"].get("c", "")) in {"R", "AL", "AN"}
        for item in fragment["chars"]
    )


def _is_duplicate_overlay(first, second):
    if _fragment_text(first) != _fragment_text(second):
        return False
    if abs(_fragment_y(first) - _fragment_y(second)) > 1.5:
        return False
    smaller_area = min(first["box"].get_area(), second["box"].get_area())
    return (
        smaller_area > 0
        and (first["box"] & second["box"]).get_area() / smaller_area >= 0.7
    )


def _needs_gap_space(left, right, size):
    left_char = left["char"]
    right_char = right["char"]
    gap = right_char["bbox"][0] - left_char["bbox"][2]
    return (
        gap > 0.18 * size
        and not left_char.get("c", "").isspace()
        and not right_char.get("c", "").isspace()
    )


def _space_fragment(source):
    char = source["char"]
    return {
        "char": {"c": " ", "origin": char["origin"], "bbox": char["bbox"]},
        "span": source["span"],
        "source_id": source["source_id"],
        "cell_id": source["cell_id"],
    }


def _repair_baseline_fragments(fragments):
    if any(_is_rtl_fragment(fragment) for fragment in fragments):
        return fragments

    hosts = []
    seen = []
    for index, fragment in sorted(
        enumerate(fragments), key=lambda item: _fragment_x0(item[1])
    ):
        if any(_is_duplicate_overlay(existing, fragment) for existing in seen):
            continue
        seen.append(fragment)
        size = fragment["size"]
        host = next(
            (
                candidate
                for candidate in hosts
                if candidate["dir"] == (1.0, 0.0)
                and fragment["dir"] == (1.0, 0.0)
                and abs(_fragment_y(candidate) - _fragment_y(fragment)) <= 1.5
                and candidate["cell_id"] == fragment["cell_id"]
                and fragment["box"].x0 - candidate["box"].x1 <= 1.5 * size
            ),
            None,
        )
        if host is None:
            hosts.append({**fragment, "index": index})
            continue

        chars = host["chars"]
        x0 = _fragment_x0(fragment)
        position = next(
            (
                char_index
                for char_index, item in enumerate(chars)
                if item["char"]["origin"][0] > x0
            ),
            len(chars),
        )
        new_chars = list(fragment["chars"])
        if position:
            left = chars[position - 1]
            if _needs_gap_space(left, new_chars[0], size):
                new_chars.insert(0, _space_fragment(left))
        if position < len(chars):
            right = chars[position]
            if _needs_gap_space(new_chars[-1], right, size):
                new_chars.append(_space_fragment(new_chars[-1]))

        host["chars"] = chars[:position] + new_chars + chars[position:]
        host["box"] |= fragment["box"]
        host["index"] = min(host["index"], index)
    return sorted(hosts, key=lambda host: host["index"])


def _host_to_line(host):
    spans = []
    for item in host["chars"]:
        char = item["char"]
        text = char.get("c", "")
        source_id = item["source_id"]
        if spans and spans[-1].get("_source_id") == source_id:
            spans[-1]["text"] += text
            spans[-1]["bbox"] = tuple(
                fitz.Rect(spans[-1]["bbox"]) | fitz.Rect(char["bbox"])
            )
        else:
            span = {
                key: value
                for key, value in item["span"].items()
                if key != "chars"
            }
            span.update(
                {
                    "text": text,
                    "bbox": tuple(fitz.Rect(char["bbox"])),
                    "_source_id": source_id,
                }
            )
            spans.append(span)
    for span in spans:
        span.pop("_source_id", None)
    return {
        "bbox": tuple(host["box"]),
        "spans": spans,
        "_baseline": _fragment_y(host),
        "_table_cell": host["cell_id"],
        "_character_ordered": True,
    }


def _normalized_raw_block(block, block_index, cells):
    if block.get("type") != 0:
        return block
    fragments = _raw_line_fragments(block, block_index, cells)
    if not fragments:
        normalized = dict(block)
        normalized["lines"] = [
            {
                **line,
                "spans": [
                    {
                        **span,
                        "text": "".join(char.get("c", "") for char in span.get("chars", [])),
                    }
                    for span in line.get("spans", [])
                ],
            }
            for line in block.get("lines", [])
        ]
        return normalized

    lines = [
        _host_to_line(host)
        for host in _repair_baseline_fragments(fragments)
    ]
    normalized = dict(block)
    normalized["lines"] = lines
    box = fitz.Rect(lines[0]["bbox"])
    for line in lines[1:]:
        box |= fitz.Rect(line["bbox"])
    normalized["bbox"] = tuple(box)
    return normalized


def _normalize_rawdict_blocks(blocks, cells=()):
    return [
        _normalized_raw_block(block, index, cells)
        for index, block in enumerate(blocks)
    ]


def _page_blocks(page):
    blocks = page.get_text("rawdict", sort=True)["blocks"]
    images = [block for block in blocks if block.get("type") == 1]
    has_text = any(block.get("type") == 0 and block.get("lines") for block in blocks)
    if images and not has_text:
        try:
            ocr = page.get_textpage_ocr(language="eng", dpi=150, full=True)
            recovered = page.get_text("rawdict", textpage=ocr)["blocks"]
            if recovered:
                blocks = recovered + images
        except (RuntimeError, ValueError):
            pass
    cells = _table_cell_rects(page)
    return _normalize_rawdict_blocks(blocks, cells)


_PDF_BULLET_GLYPHS = {
    "\uf0b7": "•",
    "\uf0a7": "▪",
    "\uf0a8": "◦",
    "\uf0d8": "➢",
}
_LIST_BULLETS = frozenset("•●◦▪▫‣⁃■○-*+")
_NUMBERED_LIST_PREFIX = re.compile(
    r"^\s*((?:\d+|[ivxlcdm]{1,8}|[a-z])[.)])(\s+)(?=\S)",
    re.IGNORECASE,
)


def _normalize_pdf_glyphs(text):
    return "".join(_PDF_BULLET_GLYPHS.get(char, char) for char in text)


def _ordered_line_spans(line):
    spans = list(line.get("spans", []))
    if line.get("_character_ordered"):
        return spans
    if spans and all(span.get("bbox") for span in spans):
        return sorted(spans, key=lambda span: (span["bbox"][0], span["bbox"][1]))
    return spans


def _needs_span_space(previous, current):
    previous_box = previous.get("bbox")
    current_box = current.get("bbox")
    previous_text = previous.get("text", "")
    current_text = current.get("text", "")
    if (
        not previous_box
        or not current_box
        or not previous_text
        or not current_text
        or previous_text[-1].isspace()
        or current_text[0].isspace()
    ):
        return False
    gap = current_box[0] - previous_box[2]
    size = max(previous.get("size", 0), current.get("size", 0))
    return gap > max(1.0, size * 0.16)


def _pdf_line_text(line):
    spans = _ordered_line_spans(line)
    parts = []
    previous = None
    for span in spans:
        if previous is not None and _needs_span_space(previous, span):
            parts.append(" ")
        parts.append(span["text"])
        previous = span
    return _normalize_pdf_glyphs("".join(parts))


def pdf_page_text(page):
    """Extract page text using the same baseline-aware character reconstruction as conversions."""
    blocks = _page_blocks(page)
    elements = [
        (fitz.Rect(block.get("bbox", (0, 0, 0, 0))), block)
        for block in blocks
        if block.get("type") == 0 and block.get("lines")
    ]
    lines = []
    for _rect, block in _reading_order(elements, page.rect.width):
        lines.extend(
            text
            for text in (_pdf_line_text(line) for line in block["lines"])
            if text.strip()
        )
    return "\n".join(lines)


def _list_item_prefix(text):
    normalized = _normalize_pdf_glyphs(text)
    leading = len(normalized) - len(normalized.lstrip())
    if leading < len(normalized) and normalized[leading] in _LIST_BULLETS:
        end = leading + 1
        if end == len(normalized) or not normalized[end].isspace():
            return None
        while end < len(normalized) and normalized[end].isspace():
            end += 1
        if end < len(normalized):
            return "List Bullet", end, normalized[leading]
    return None


def _numbering_values(marker):
    token = marker[:-1].lower()
    if token.isdigit():
        return [("number", int(token))]

    values = []
    if len(token) == 1 and token.isalpha():
        values.append(("letter", ord(token) - ord("a") + 1))
    roman_values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    if token and all(char in roman_values for char in token):
        total = 0
        previous = 0
        for char in reversed(token):
            value = roman_values[char]
            total += -value if value < previous else value
            previous = max(previous, value)
        values.append(("roman", total))
    return values


def _list_item_prefixes(lines):
    prefixes = []
    numbered = []
    for line in lines:
        text = _pdf_line_text(line)
        bullet = _list_item_prefix(text)
        match = _NUMBERED_LIST_PREFIX.match(text) if bullet is None else None
        prefixes.append(bullet)
        numbered.append(
            (match.end(), match.group(1))
            if match
            else None
        )

    def follows(previous, current):
        previous_values = _numbering_values(previous[1])
        current_values = _numbering_values(current[1])
        return any(
            kind == next_kind and value + 1 == next_value
            for kind, value in previous_values
            for next_kind, next_value in current_values
        )

    def wrapped_lines_between(start, end):
        if end == start + 1:
            return True
        start_box = lines[start].get("bbox")
        end_box = lines[end].get("bbox")
        if not start_box or not end_box or abs(end_box[0] - start_box[0]) > 8:
            return False
        previous_y = start_box[1]
        for line_index in range(start + 1, end):
            line = lines[line_index]
            text = _pdf_line_text(line)
            box = line.get("bbox")
            if (
                not text.strip()
                or _list_item_prefix(text)
                or _NUMBERED_LIST_PREFIX.match(text)
                or not box
                or box[0] <= start_box[0] + 8
                or box[1] < previous_y
            ):
                return False
            previous_y = box[1]
        return end_box[1] > previous_y

    numbered_indices = [index for index, item in enumerate(numbered) if item]
    sequence_start = 0
    while sequence_start < len(numbered_indices):
        sequence = [numbered_indices[sequence_start]]
        while sequence_start + 1 < len(numbered_indices):
            current_index = sequence[-1]
            next_index = numbered_indices[sequence_start + 1]
            if not follows(numbered[current_index], numbered[next_index]):
                break
            if not wrapped_lines_between(current_index, next_index):
                break
            sequence.append(next_index)
            sequence_start += 1
        if len(sequence) >= 2:
            for item_index in sequence:
                prefix_length, marker = numbered[item_index]
                prefixes[item_index] = "List Number", prefix_length, marker
        sequence_start += 1
    return prefixes


def _append_pdf_line(paragraph, line, prefix_length=0, separate=False):
    if separate:
        paragraph.add_run(" ")
    remaining = prefix_length
    previous = None
    for span in _ordered_line_spans(line):
        text = _normalize_pdf_glyphs(span["text"])
        if previous is not None and _needs_span_space(previous, span):
            if remaining:
                remaining -= 1
            else:
                paragraph.add_run(" ")
        if remaining:
            skipped = min(remaining, len(text))
            text = text[skipped:]
            remaining -= skipped
        if text:
            _span_run(paragraph, {**span, "text": text})
        previous = span


def _repeated_page_marginals(pdf, blocks_by_page):
    if len(pdf) < 2:
        return {"header": [], "footer": []}

    occurrences = {"header": {}, "footer": {}}
    samples = {"header": {}, "footer": {}}
    for page_index, (page, blocks) in enumerate(zip(pdf, blocks_by_page)):
        top_limit = page.rect.height * 0.15
        bottom_limit = page.rect.height * 0.85
        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                text = _pdf_line_text(line).strip()
                key = " ".join(text.split()).casefold()
                if not key:
                    continue
                bbox = line["bbox"]
                role = "header" if bbox[3] <= top_limit else "footer" if bbox[1] >= bottom_limit else None
                if not role:
                    continue
                occurrences[role].setdefault(key, set()).add(page_index)
                samples[role].setdefault(key, (text, bbox[1], bbox[0]))

    minimum_pages = len(pdf)
    result = {}
    for role in ("header", "footer"):
        repeated = [key for key, pages in occurrences[role].items() if len(pages) >= minimum_pages]
        result[role] = [
            (key, samples[role][key][0])
            for key in sorted(repeated, key=lambda value: samples[role][value][1:])
        ]
    return result


def _without_repeated_marginals(blocks, page, marginals):
    margin_keys = {role: {key for key, _ in marginals[role]} for role in ("header", "footer")}
    filtered = []
    for block in blocks:
        if block.get("type") != 0:
            filtered.append(block)
            continue
        retained = []
        for line in block.get("lines", []):
            text = _pdf_line_text(line).strip()
            key = " ".join(text.split()).casefold()
            bbox = line["bbox"]
            role = "header" if bbox[3] <= page.rect.height * 0.15 else (
                "footer" if bbox[1] >= page.rect.height * 0.85 else None
            )
            if role and key in margin_keys[role]:
                continue
            retained.append(line)
        if retained:
            block["lines"] = retained
            rects = [fitz.Rect(line["bbox"]) for line in retained]
            block["bbox"] = (
                min(rect.x0 for rect in rects),
                min(rect.y0 for rect in rects),
                max(rect.x1 for rect in rects),
                max(rect.y1 for rect in rects),
            )
            filtered.append(block)
    return filtered


def _set_section_marginals(section, marginals):
    for role, part in (("header", section.header), ("footer", section.footer)):
        text = "\n".join(value for _, value in marginals[role])
        if text:
            part.paragraphs[0].text = text


def pdf_to_docx(data):
    output = Document()
    with open_pdf_checked(data) as pdf:
        if not len(pdf):
            raise ValueError("PDF has no pages.")
        body = _body_size(pdf)
        blocks_by_page = [_page_blocks(page) for page in pdf]
        first = pdf[0]
        marginals = _repeated_page_marginals(pdf, blocks_by_page)
        section = output.sections[0]
        section.page_width, section.page_height = Pt(first.rect.width), Pt(first.rect.height)
        _set_section_marginals(section, marginals)
        first_blocks = _without_repeated_marginals(blocks_by_page[0], first, marginals)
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
                    _set_section_marginals(section, marginals)
                else:
                    output.add_page_break()
            blocks = first_blocks if index == 0 else _without_repeated_marginals(
                blocks_by_page[index], page, marginals
            )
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
                list_items = _list_item_prefixes(lines)
                if any(list_items):
                    normal_para = None
                    active_list = None
                    previous = ""
                    for line, list_item in zip(lines, list_items):
                        line_rect = fitz.Rect(line["bbox"])
                        if list_item:
                            style, prefix_length, _marker = list_item
                            para = output.add_paragraph(
                                style=style if style == "List Bullet" else None
                            )
                            if style == "List Number":
                                para.add_run(f"{_marker} ")
                            para.alignment = _alignment(line_rect, page.rect.width, left, right)
                            para.paragraph_format.space_before = Pt(0)
                            para.paragraph_format.space_after = Pt(5)
                            _append_pdf_line(para, line, prefix_length)
                            active_list = (para, line_rect.x0, line_rect.y0)
                            normal_para = None
                            previous = ""
                        elif active_list and line_rect.x0 > active_list[1] + 8 and line_rect.y0 > active_list[2]:
                            _append_pdf_line(active_list[0], line, separate=True)
                            active_list = (active_list[0], active_list[1], line_rect.y0)
                        else:
                            active_list = None
                            if normal_para is None:
                                normal_para = output.add_paragraph(style=f"Heading {level}" if level else None)
                                normal_para.alignment = _alignment(rect, page.rect.width, left, right)
                                normal_para.paragraph_format.space_before = Pt(0)
                                normal_para.paragraph_format.space_after = Pt(5 if not level else 8)
                            current = _pdf_line_text(line)
                            separate = bool(
                                previous and current
                                and not previous.endswith((" ", "-"))
                                and not current.startswith(" ")
                            )
                            _append_pdf_line(normal_para, line, separate=separate)
                            previous = current
                    continue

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
                    current = _pdf_line_text(line)
                    separate = bool(
                        previous and current
                        and not previous.endswith((" ", "-"))
                        and not current.startswith(" ")
                    )
                    _append_pdf_line(para, line, separate=separate)
                    previous = current
    out = BytesIO()
    output.save(out)
    return out.getvalue()


def pdf_to_markdown(data):
    pages = []
    with open_pdf_checked(data) as pdf:
        body = _body_size(pdf)
        blocks_by_page = [_page_blocks(page) for page in pdf]
        for page, page_blocks in zip(pdf, blocks_by_page):
            parts = []
            tables = []
            try:
                if page.get_drawings():
                    tables = [(fitz.Rect(t.bbox), t.extract()) for t in page.find_tables().tables]
            except (ValueError, RuntimeError, AttributeError):
                pass
            elements = [(fitz.Rect(b["bbox"]), "block", b) for b in page_blocks]
            elements += [(rect, "table", rows) for rect, rows in tables if rows]
            elements = _reading_order(elements, page.rect.width)
            for rect, kind, block in elements:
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
                list_items = _list_item_prefixes(lines)
                for line, list_item in zip(lines, list_items):
                    chunks = []
                    remaining = list_item[1] if list_item else 0
                    for span in line["spans"]:
                        text = _normalize_pdf_glyphs(span["text"])
                        if remaining:
                            skipped = min(remaining, len(text))
                            text = text[skipped:]
                            remaining -= skipped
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
                    line_value = "".join(chunks).strip()
                    if list_item and line_value:
                        prefix = "- " if list_item[0] == "List Bullet" else list_item[2] + " "
                        line_value = prefix + line_value
                    formatted.append(line_value)
                joiner = "\n" if any(list_items) else " "
                value = joiner.join(formatted).strip()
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
    soup = BeautifulSoup(decode_text(data), "html.parser")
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


def docx_to_pdf(data, css, warning_callback=None, processing_started_callback=None):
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
                with _LIBREOFFICE_LOCK:
                    if processing_started_callback:
                        processing_started_callback()
                    subprocess.run([office, "-env:UserInstallation=" + profile, "--headless",
                                    "--convert-to", "pdf", "--outdir", folder, str(source)],
                                   capture_output=True, timeout=LIBREOFFICE_TIMEOUT_SECONDS, check=True)
                result = source.with_suffix(".pdf")
                if result.exists():
                    return optimize_generated_pdf(result.read_bytes())
                logger.warning("LibreOffice did not create a PDF; using fallback PDF renderer.")
            except (OSError, subprocess.SubprocessError):
                logger.warning("LibreOffice conversion failed; using fallback PDF renderer.", exc_info=True)
    if not office and processing_started_callback:
        processing_started_callback()
    logger.warning(FALLBACK_LAYOUT_WARNING)
    if warning_callback:
        warning_callback(FALLBACK_LAYOUT_WARNING)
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
    return optimize_generated_pdf(out.getvalue())
