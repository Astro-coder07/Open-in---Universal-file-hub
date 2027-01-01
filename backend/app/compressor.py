from io import BytesIO
import fitz  # PyMuPDF
from PIL import Image, ImageOps, ImageSequence

from .image_utils import has_transparency, open_oriented_image
from .pdf_validation import open_pdf_checked

LEVEL_QUALITY = {
    "low": 80,     # light compression, high quality
    "medium": 55,  # balanced
    "high": 30,    # aggressive compression
}
LEVEL_SCALE = {"low": 1.0, "medium": 0.9, "high": 0.75}
PNG_COLORS = {"low": 256, "medium": 128, "high": 64}
PDF_IMAGE_SETTINGS = {
    "low": (180, 82),
    "medium": (144, 65),
    "high": (96, 45),
}


def _encode_image(image: Image.Image, file_type: str, quality: int, colors: int | None = None) -> bytes:
    buf = BytesIO()
    if file_type == "png":
        has_alpha = "A" in image.getbands() or image.info.get("transparency") is not None
        source = image.convert("RGBA" if has_alpha else "RGB")
        encoded = source.quantize(colors=colors, method=Image.Quantize.FASTOCTREE) if colors else source
        encoded.save(buf, format="PNG", optimize=True, compress_level=9)
    elif file_type in ("jpg", "jpeg"):
        encoded = image if image.mode in ("RGB", "CMYK") else image.convert("RGB")
        encoded.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
    elif file_type == "webp":
        image.save(buf, format="WEBP", quality=quality, method=6)
    else:
        raise ValueError(f"Compression is not supported for type: {file_type}")
    return buf.getvalue()


def _encode_animated_webp(frames, durations, loop, quality, scale):
    encoded_frames = []
    for frame in frames:
        image = ImageOps.exif_transpose(frame.copy())
        if scale < 1:
            image.thumbnail(
                (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                Image.Resampling.LANCZOS,
            )
        image = image.convert("RGBA" if has_transparency(image) else "RGB")
        encoded_frames.append(image)
    buf = BytesIO()
    encoded_frames[0].save(
        buf,
        format="WEBP",
        save_all=True,
        append_images=encoded_frames[1:],
        duration=durations,
        loop=loop,
        quality=quality,
        method=6,
    )
    return buf.getvalue()


def compress_image(data: bytes, file_type: str, level: str = "medium", target_kb: int | None = None) -> bytes:
    if file_type == "webp":
        with Image.open(BytesIO(data)) as source:
            if getattr(source, "is_animated", False) and source.n_frames > 1:
                frames = []
                durations = []
                for frame in ImageSequence.Iterator(source):
                    frames.append(frame.copy())
                    durations.append(frame.info.get("duration", source.info.get("duration", 100)))
                loop = source.info.get("loop", 0)
                normalized_level = level if level in LEVEL_QUALITY else "medium"
                if target_kb is None:
                    candidate = _encode_animated_webp(
                        frames,
                        durations,
                        loop,
                        LEVEL_QUALITY[normalized_level],
                        LEVEL_SCALE[normalized_level],
                    )
                    return candidate if len(candidate) < len(data) else data

                target_bytes = target_kb * 1024
                if len(data) <= target_bytes:
                    return data
                best = data
                scale = 1.0
                for _ in range(10):
                    for quality in (95, 85, 75, 65, 55, 45, 35, 25, 15):
                        candidate = _encode_animated_webp(frames, durations, loop, quality, scale)
                        if len(candidate) < len(best):
                            best = candidate
                        if len(candidate) <= target_bytes:
                            return candidate
                    if min(frames[0].size) <= 32:
                        break
                    scale *= 0.75
                return best

    img = open_oriented_image(data)
    normalized_level = level if level in LEVEL_QUALITY else "medium"
    if target_kb is None:
        scale = LEVEL_SCALE[normalized_level]
        work_img = img.copy()
        if scale < 1:
            work_img.thumbnail(
                (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                Image.Resampling.LANCZOS,
            )
        candidate = _encode_image(
            work_img,
            file_type,
            LEVEL_QUALITY[normalized_level],
            PNG_COLORS[normalized_level] if file_type == "png" else None,
        )
        return candidate if len(candidate) < len(data) else data

    target_bytes = target_kb * 1024
    if len(data) <= target_bytes:
        return data
    best = data
    scale = 1.0
    for _ in range(10):
        work_img = img.copy()
        if scale < 1:
            work_img.thumbnail(
                (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                Image.Resampling.LANCZOS,
            )
        if file_type == "png":
            candidates = (
                _encode_image(work_img, file_type, 0, colors)
                for colors in (256, 192, 128, 64, 32)
            )
        else:
            candidates = (
                _encode_image(work_img, file_type, quality)
                for quality in (95, 85, 75, 65, 55, 45, 35, 25, 15)
            )
        for candidate in candidates:
            if len(candidate) < len(best):
                best = candidate
            if len(candidate) <= target_bytes:
                return candidate
        if min(work_img.size) <= 32:
            break
        scale *= 0.75
    return best


def _compress_pdf_images(doc: fitz.Document, level: str) -> None:
    dpi, quality = PDF_IMAGE_SETTINGS.get(level, PDF_IMAGE_SETTINGS["medium"])
    usages = {}
    for page_index, page in enumerate(doc):
        for image in page.get_images(full=True):
            xref, smask = image[0], image[1]
            if xref <= 0 or smask:
                continue
            for rect in page.get_image_rects(xref):
                usage = usages.setdefault(xref, {"page": page_index, "width": 0.0, "height": 0.0})
                usage["width"] = max(usage["width"], rect.width)
                usage["height"] = max(usage["height"], rect.height)

    for xref, usage in usages.items():
        try:
            extracted = doc.extract_image(xref)
            raw = extracted["image"]
            with Image.open(BytesIO(raw)) as image:
                if "A" in image.getbands() or image.info.get("transparency") is not None:
                    continue
                target_size = (
                    max(1, round(usage["width"] * dpi / 72)),
                    max(1, round(usage["height"] * dpi / 72)),
                )
                work_img = image.copy()
                work_img.thumbnail(target_size, Image.Resampling.LANCZOS)
                candidate = _encode_image(work_img, "jpg", quality)
            if len(candidate) < len(raw):
                doc[usage["page"]].replace_image(xref, stream=candidate)
        except (KeyError, OSError, ValueError, RuntimeError):
            continue


def compress_pdf(data: bytes, level: str = "medium", target_kb: int | None = None) -> bytes:
    with open_pdf_checked(data) as doc:
        garbage = 4 if level == "high" else (3 if level == "medium" else 1)
        out = doc.tobytes(garbage=garbage, deflate=True, clean=True)
        best = out if len(out) < len(data) else data
        if level == "high" and (target_kb is None or len(out) > target_kb * 1024):
            # Also try subsetting fonts / removing unused objects
            try:
                doc.subset_fonts()
                subset_out = doc.tobytes(garbage=4, deflate=True, clean=True)
                if len(subset_out) < len(best):
                    best = subset_out
            except Exception:
                pass

        _compress_pdf_images(doc, level)
        image_out = doc.tobytes(garbage=4, deflate=True, clean=True)
        if len(image_out) < len(best):
            best = image_out

        if target_kb is not None and len(best) > target_kb * 1024 and len(doc) > 0:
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
                if len(candidate) < len(best):
                    best = candidate
                if len(best) <= target_bytes:
                    break
        return best


def compress_file(data: bytes, file_type: str, level: str = "medium", target_kb: int | None = None) -> bytes:
    if file_type == "pdf":
        return compress_pdf(data, level=level, target_kb=target_kb)
    if file_type in ("png", "jpg", "webp"):
        return compress_image(data, file_type=file_type, level=level, target_kb=target_kb)
    raise ValueError(f"Compression is not supported for type: {file_type}")
