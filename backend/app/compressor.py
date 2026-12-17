from io import BytesIO
import fitz  # PyMuPDF
from PIL import Image

LEVEL_QUALITY = {
    "low": 80,     # light compression, high quality
    "medium": 55,  # balanced
    "high": 30,    # aggressive compression
}


def compress_image(data: bytes, file_type: str, level: str = "medium", target_kb: int | None = None) -> bytes:
    img = Image.open(BytesIO(data))
    if file_type in ("jpg", "jpeg") and img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    pil_fmt = "JPEG" if file_type in ("jpg", "jpeg") else file_type.upper()

    if target_kb is None:
        quality = LEVEL_QUALITY.get(level, 55)
        buf = BytesIO()
        if pil_fmt == "PNG":
            img.save(buf, format="PNG", optimize=True, compress_level=9)
        else:
            img.save(buf, format=pil_fmt, quality=quality, optimize=True)
        return buf.getvalue()

    target_bytes = target_kb * 1024
    # Binary search quality, then downscale if still over target
    work_img = img.copy()
    for _ in range(5):
        low_q, high_q = 10, 95
        best_buf: bytes | None = None
        while low_q <= high_q:
            mid_q = (low_q + high_q) // 2
            buf = BytesIO()
            if pil_fmt == "PNG":
                work_img.save(buf, format="PNG", optimize=True, compress_level=9)
                out = buf.getvalue()
                if len(out) <= target_bytes:
                    return out
                break
            else:
                work_img.save(buf, format=pil_fmt, quality=mid_q, optimize=True)
                out = buf.getvalue()
                if len(out) <= target_bytes:
                    best_buf = out
                    low_q = mid_q + 1
                else:
                    high_q = mid_q - 1
        if best_buf is not None:
            return best_buf
        # Downscale by 75% and retry
        w, h = work_img.size
        if w < 64 or h < 64:
            break
        work_img = work_img.resize((int(w * 0.75), int(h * 0.75)), Image.Resampling.LANCZOS)

    buf = BytesIO()
    work_img.save(buf, format=pil_fmt, optimize=True)
    return buf.getvalue()


def compress_pdf(data: bytes, level: str = "medium", target_kb: int | None = None) -> bytes:
    with fitz.open(stream=data, filetype="pdf") as doc:
        garbage = 4 if level == "high" else (3 if level == "medium" else 1)
        out = doc.tobytes(garbage=garbage, deflate=True, clean=True)
        if level == "high" and (target_kb is None or len(out) > target_kb * 1024):
            # Also try subsetting fonts / removing unused objects
            try:
                doc.subset_fonts()
                subset_out = doc.tobytes(garbage=4, deflate=True, clean=True)
                if len(subset_out) < len(out):
                    out = subset_out
            except Exception:
                pass

        if target_kb is not None and len(out) > target_kb * 1024 and len(doc) > 0:
            target_bytes = target_kb * 1024
            # Progressive raster-JPEG fallback for heavy scanned/image PDFs to meet strict KB portals
            for dpi, quality in ((120, 70), (96, 55), (72, 42), (60, 30)):
                rebuilt = fitz.open()
                for page in doc:
                    pix = page.get_pixmap(dpi=dpi)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    img_buf = BytesIO()
                    img.save(img_buf, format="JPEG", quality=quality, optimize=True)
                    new_page = rebuilt.new_page(width=page.rect.width, height=page.rect.height)
                    new_page.insert_image(page.rect, stream=img_buf.getvalue())
                candidate = rebuilt.tobytes(garbage=4, deflate=True)
                rebuilt.close()
                if len(candidate) < len(out):
                    out = candidate
                if len(out) <= target_bytes:
                    break
        return out


def compress_file(data: bytes, file_type: str, level: str = "medium", target_kb: int | None = None) -> bytes:
    if file_type == "pdf":
        return compress_pdf(data, level=level, target_kb=target_kb)
    if file_type in ("png", "jpg", "webp"):
        return compress_image(data, file_type=file_type, level=level, target_kb=target_kb)
    raise ValueError(f"Compression is not supported for type: {file_type}")
