import difflib
import re
import zipfile
from io import BytesIO
from typing import Any

import fitz  # PyMuPDF

from .converters import convert_file
from .image_utils import composite_on_white, has_transparency, open_oriented_image
from .pdf_validation import open_pdf_checked
from .text_utils import decode_text

MAX_REDACTION_PDF_PAGES = 25
_PAGE_SPEC_PATTERN = re.compile(r"^\d+(?:\s*-\s*\d+)?$")
_PAGE_SPEC_HELP = "Enter pages like 1-3, 5."

PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "emails": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phones": re.compile(
        r"(?<!\d)(?:\+?91[\s.-]*)?[6-9]\d{4}[\s.-]?\d{5}(?!\d)"
        r"|(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\b\d{10}\b)"
    ),
    "cards_or_ids": re.compile(
        r"\b(?:\d{4}[\s-]?){3}\d{4}\b"
        r"|\b(?:\d{4}[\s.-]){2}\d{4}\b"
        r"|\b\d{3}-\d{2}-\d{4}\b"
        r"|\b[A-Z]{5}\d{4}[A-Z]\b",
        re.IGNORECASE,
    ),
}


def _parse_page_spec(spec: str, total_pages: int) -> list[int]:
    """Parse 1-based page specification like '1-3, 5' into 0-based sorted indices."""
    s = spec.strip().lower()
    if not s or s == "all":
        return list(range(total_pages))
    indices: list[int] = []
    seen: set[int] = set()
    for part in s.split(","):
        part = part.strip()
        if not part:
            raise ValueError(_PAGE_SPEC_HELP)
        if not _PAGE_SPEC_PATTERN.fullmatch(part):
            raise ValueError(_PAGE_SPEC_HELP)
        if "-" in part:
            bounds = part.split("-", 1)
            try:
                start = max(1, int(bounds[0].strip()))
                end = min(total_pages, int(bounds[1].strip()))
            except ValueError as exc:
                raise ValueError(_PAGE_SPEC_HELP) from exc
            for p in range(start, end + 1):
                if (p - 1) not in seen:
                    seen.add(p - 1)
                    indices.append(p - 1)
        else:
            try:
                p = int(part)
            except ValueError as exc:
                raise ValueError(_PAGE_SPEC_HELP) from exc
            if 1 <= p <= total_pages and (p - 1) not in seen:
                seen.add(p - 1)
                indices.append(p - 1)
    if not indices:
        raise ValueError(f"No valid pages matched '{spec}' (document has {total_pages} pages).")
    return indices


def inspect_file_xray(data: bytes, file_type: str) -> dict[str, Any]:
    """Extract lightweight document X-Ray: page count, word count, image count, metadata, PII hits."""
    xray: dict[str, Any] = {
        "pages": None,
        "words": 0,
        "images": 0,
        "encrypted": False,
        "metadata": {},
        "pii": {"emails": 0, "phones": 0, "cards_or_ids": 0},
    }
    text = ""
    if file_type == "pdf":
        try:
            with open_pdf_checked(data, allow_encrypted=True) as doc:
                xray["encrypted"] = bool(doc.needs_pass)
                if not doc.needs_pass:
                    xray["pages"] = len(doc)
                    xray["images"] = sum(len(p.get_images()) for p in doc)
                    text = "\n".join(p.get_text("text") for p in doc)
                    raw_meta = doc.metadata or {}
                    xray["metadata"] = {k: v for k, v in raw_meta.items() if v}
        except Exception:
            pass
    elif file_type in ("png", "jpg", "webp", "gif"):
        try:
            img = Image.open(BytesIO(data))
            xray["images"] = 1
            xray["metadata"] = {"dimensions": f"{img.width}x{img.height}", "mode": img.mode}
        except Exception:
            pass
    elif file_type in ("docx", "md", "txt", "html"):
        try:
            text = decode_text(data) if file_type in ("md", "txt", "html") else convert_file(data, file_type, "txt").decode("utf-8")
        except Exception:
            text = ""

    if text:
        xray["words"] = len(text.split())
        for key, pat in PII_PATTERNS.items():
            xray["pii"][key] = len(pat.findall(text))
    return xray


def split_pdf(data: bytes, pages_spec: str = "all") -> tuple[bytes, str]:
    """Split PDF. If pages_spec=='all', returns a ZIP of single-page PDFs; otherwise extracts selected pages into one PDF."""
    with open_pdf_checked(data) as src:
        total = len(src)
        if total == 0:
            raise ValueError("PDF has no pages.")
        if pages_spec.strip().lower() == "all":
            buf = BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for i in range(total):
                    single = fitz.open()
                    single.insert_pdf(src, from_page=i, to_page=i)
                    zf.writestr(f"page_{i + 1:03d}.pdf", single.tobytes(garbage=3, deflate=True))
                    single.close()
            return buf.getvalue(), "split_pages.zip"

        selected = _parse_page_spec(pages_spec, total)
        out = fitz.open()
        for idx in selected:
            out.insert_pdf(src, from_page=idx, to_page=idx)
        out_bytes = out.tobytes(garbage=3, deflate=True)
        out.close()
        return out_bytes, "extracted_pages.pdf"


def rotate_pdf(data: bytes, angle: int = 90, pages_spec: str = "all") -> bytes:
    if angle not in (90, 180, 270):
        raise ValueError("Rotation angle must be 90, 180, or 270.")
    with open_pdf_checked(data) as doc:
        indices = _parse_page_spec(pages_spec, len(doc))
        for idx in indices:
            page = doc[idx]
            page.set_rotation((page.rotation + angle) % 360)
        return doc.tobytes(garbage=3, deflate=True)


def watermark_pdf(data: bytes, text: str = "CONFIDENTIAL", opacity: float = 0.22) -> bytes:
    clean_text = text.strip() or "CONFIDENTIAL"
    alpha = max(0.05, min(0.85, opacity))
    with open_pdf_checked(data) as doc:
        for page in doc:
            rect = page.rect
            font_size = max(24, min(64, int(rect.width / max(6, len(clean_text)) * 1.35)))
            center = fitz.Point(rect.width / 2, rect.height / 2)
            # Draw diagonal watermark via rotated morph around page center
            tw = fitz.TextWriter(rect)
            text_len = fitz.get_text_length(clean_text, fontname="helv", fontsize=font_size)
            start = fitz.Point(center.x - text_len / 2, center.y)
            tw.append(start, clean_text, font=fitz.Font("helv"), fontsize=font_size)
            tw.write_text(
                page,
                color=(0.82, 0.38, 0.28),
                opacity=alpha,
                morph=(center, fitz.Matrix(35)),
            )
        return doc.tobytes(garbage=3, deflate=True)


def add_page_numbers(data: bytes, start_from: int = 1) -> bytes:
    with open_pdf_checked(data) as doc:
        total = len(doc)
        for i, page in enumerate(doc):
            label = f"{i + start_from} / {total + start_from - 1}"
            rect = page.rect
            box = fitz.Rect(0, rect.height - 32, rect.width, rect.height - 10)
            page.insert_textbox(
                box,
                label,
                fontsize=10,
                fontname="helv",
                color=(0.35, 0.35, 0.4),
                align=fitz.TEXT_ALIGN_CENTER,
            )
        return doc.tobytes(garbage=3, deflate=True)


def protect_pdf(data: bytes, password: str) -> bytes:
    if not password:
        raise ValueError("Password cannot be empty.")
    with open_pdf_checked(data) as doc:
        return doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw=password,
            owner_pw=password,
            garbage=3,
            deflate=True,
        )


def unlock_pdf(data: bytes, password: str) -> bytes:
    with open_pdf_checked(data, allow_encrypted=True) as doc:
        if doc.needs_pass:
            if not doc.authenticate(password):
                raise ValueError("Incorrect PDF password.")
        return doc.tobytes(encryption=fitz.PDF_ENCRYPT_NONE, garbage=3, deflate=True)


def images_to_pdf(images: list[bytes]) -> bytes:
    if not images:
        raise ValueError("Upload at least 1 image.")
    out = fitz.open()
    for raw in images:
        img = open_oriented_image(raw)
        img = composite_on_white(img) if has_transparency(img) else img.convert("RGB")
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=92)
        w, h = img.size
        page = out.new_page(width=w, height=h)
        page.insert_image(fitz.Rect(0, 0, w, h), stream=buf.getvalue())
    pdf_bytes = out.tobytes(garbage=3, deflate=True)
    out.close()
    return pdf_bytes


def redact_pii_pdf(
    data: bytes,
    strip_metadata: bool = True,
    custom_terms: list[str] | None = None,
    allow_unchecked_images: bool = False,
) -> tuple[bytes, dict[str, int]]:
    """Destructively redact PII (emails, phones, card/SSN numbers, custom terms) and strip metadata."""
    stats = {
        "emails": 0,
        "phones": 0,
        "cards_or_ids": 0,
        "custom": 0,
        "metadata_stripped": 0,
        "images_unchecked": 0,
        "image_pages": 0,
    }
    terms = [t.strip() for t in (custom_terms or []) if t.strip()]

    with open_pdf_checked(data) as doc:
        if len(doc) > MAX_REDACTION_PDF_PAGES:
            raise ValueError(
                f"Privacy redaction supports PDFs with up to {MAX_REDACTION_PDF_PAGES} pages. "
                "Split the PDF and try again."
            )
        for page in doc:
            page_text = page.get_text("text")
            ocr_textpage = None
            image_page = bool(page.get_images(full=True))
            if image_page:
                stats["image_pages"] += 1
                try:
                    ocr_textpage = page.get_textpage_ocr(language="eng", dpi=300, full=True)
                    page_text = "\n".join(
                        text for text in (page_text, ocr_textpage.extractText()) if text
                    )
                except (OSError, RuntimeError, ValueError):
                    ocr_textpage = None
                if ocr_textpage is None or not page_text.strip():
                    if not allow_unchecked_images:
                        raise ValueError(
                            f"Page {page.number + 1} contains images that could not be OCR-checked. "
                            "Explicitly confirm that image text may remain unredacted to continue."
                        )
                    stats["images_unchecked"] += 1
                    page_text = page.get_text("text")

            search_textpages = [None]
            if ocr_textpage is not None:
                search_textpages.append(ocr_textpage)

            def search_rectangles(term):
                rectangles = []
                for textpage in search_textpages:
                    options = {"textpage": textpage} if textpage is not None else {}
                    for rect in page.search_for(term, **options):
                        area = rect.get_area()
                        duplicate = any(
                            area > 0
                            and other.get_area() > 0
                            and (rect & other).get_area() / min(area, other.get_area()) >= 0.65
                            for other in rectangles
                        )
                        if not duplicate:
                            rectangles.append(rect)
                return rectangles

            found_rects = []
            for key, pat in PII_PATTERNS.items():
                matches = set(pat.findall(page_text))
                for m in matches:
                    rects = search_rectangles(m)
                    if rects:
                        stats[key] += len(rects)
                        found_rects.extend(rects)
            for term in terms:
                rects = search_rectangles(term)
                if rects:
                    stats["custom"] += len(rects)
                    found_rects.extend(rects)

            for r in found_rects:
                page.add_redact_annot(r, fill=(0.06, 0.06, 0.08))
            if found_rects:
                page.apply_redactions(images=2 if image_page else 0)

        if strip_metadata:
            old_meta = {k: v for k, v in (doc.metadata or {}).items() if v}
            stats["metadata_stripped"] = len(old_meta)
            doc.set_metadata({})
            try:
                doc.del_xml_metadata()
            except Exception:
                pass

        out_bytes = doc.tobytes(garbage=4, deflate=True, clean=True)
        return out_bytes, stats


def compare_documents(
    data_a: bytes,
    type_a: str,
    data_b: bytes,
    type_b: str,
) -> dict[str, Any]:
    """Compare text across two files (PDF/DOCX/MD/TXT/HTML) and return similarity + structured diff."""
    def _extract(data: bytes, ftype: str) -> str:
        if ftype == "txt":
            return decode_text(data)
        return convert_file(data, ftype, "txt").decode("utf-8")

    text_a = _extract(data_a, type_a)
    text_b = _extract(data_b, type_b)

    lines_a = text_a.splitlines()
    lines_b = text_b.splitlines()
    similarity = round(difflib.SequenceMatcher(None, text_a, text_b).ratio() * 100, 1)

    diff_lines: list[dict[str, str]] = []
    added = 0
    removed = 0
    for raw in difflib.unified_diff(lines_a, lines_b, fromfile="Original", tofile="Updated", lineterm=""):
        if raw.startswith("+++") or raw.startswith("---"):
            continue
        if raw.startswith("@@"):
            diff_lines.append({"kind": "hunk", "text": raw})
        elif raw.startswith("+"):
            added += 1
            diff_lines.append({"kind": "add", "text": raw[1:]})
        elif raw.startswith("-"):
            removed += 1
            diff_lines.append({"kind": "del", "text": raw[1:]})
        else:
            diff_lines.append({"kind": "ctx", "text": raw[1:] if raw.startswith(" ") else raw})

    return {
        "similarity_pct": similarity,
        "added_lines": added,
        "removed_lines": removed,
        "diff": diff_lines[:400],
    }
