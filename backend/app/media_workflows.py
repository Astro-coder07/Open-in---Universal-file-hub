import base64
import json
import subprocess
import tempfile
from pathlib import Path

import fitz
from PIL import Image
from io import BytesIO

from .pdf_validation import open_pdf_checked


def render_pdf_page(path: str, page_number: int, zoom: float = 1.0) -> tuple[bytes, int]:
    with open(path, "rb") as source:
        data = source.read()
    with open_pdf_checked(data) as doc:
        if not 1 <= page_number <= len(doc):
            raise ValueError("Page number is out of range.")
        page = doc[page_number - 1]
        scale = min(2.5 * max(.5, min(zoom, 2.0)), 2200 / max(page.rect.width, page.rect.height))
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes("png"), len(doc)


def pdf_previews(data: bytes) -> list[dict[str, str | int]]:
    with open_pdf_checked(data) as doc:
        if len(doc) > 100:
            raise ValueError("The visual editor supports up to 100 pages at a time.")
        previews = []
        for index, page in enumerate(doc):
            scale = min(180 / page.rect.width, 230 / page.rect.height, 1)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            image = base64.b64encode(pix.tobytes("png")).decode("ascii")
            previews.append({"index": index, "image": "data:image/png;base64," + image})
        return previews


def arrange_pdf(data: bytes, order_json: str) -> bytes:
    order = json.loads(order_json)
    if not isinstance(order, list) or not order:
        raise ValueError("Keep at least one page.")
    with open_pdf_checked(data) as source, fitz.open() as output:
        for item in order:
            index = int(item["index"])
            rotation = int(item.get("rotation", 0))
            if index < 0 or index >= len(source) or rotation not in (0, 90, 180, 270):
                raise ValueError("Invalid page selection.")
            output.insert_pdf(source, from_page=index, to_page=index)
            page = output[-1]
            page.set_rotation((page.rotation + rotation) % 360)
        return output.tobytes(garbage=3, deflate=True)


def ocr_markdown(data: bytes, filename: str) -> str:
    if filename.lower().endswith(".pdf"):
        with open_pdf_checked(data) as doc:
            if len(doc) > 30:
                raise ValueError("OCR supports up to 30 PDF pages at a time.")
            images = [page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False).tobytes("png") for page in doc]
    else:
        with Image.open(BytesIO(data)) as image:
            buffer = BytesIO()
            image.convert("RGB").save(buffer, format="PNG")
            images = [buffer.getvalue()]
    pages = []
    for index, image in enumerate(images, 1):
        try:
            result = subprocess.run(
                ["tesseract", "stdin", "stdout"], input=image, capture_output=True, timeout=60, check=True
            )
        except FileNotFoundError as exc:
            raise ValueError("OCR requires Tesseract on the server.") from exc
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            raise ValueError("OCR could not finish this page.") from exc
        text = result.stdout.decode("utf-8", errors="replace").strip()
        pages.append((f"## Page {index}\n\n" if len(images) > 1 else "") + text)
    return "\n\n".join(pages).strip()


def trim_media(data: bytes, start: float, end: float, is_video: bool) -> tuple[bytes, str]:
    if start < 0 or end <= start or end - start > 300:
        raise ValueError("Choose a valid range up to five minutes long.")
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "input"
        output = Path(folder) / ("clip.mp4" if is_video else "clip.mp3")
        source.write_bytes(data)
        codecs = ["-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart"] if is_video else ["-vn", "-c:a", "libmp3lame"]
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", str(start), "-i", str(source), "-t", str(end - start), *codecs, str(output)],
                capture_output=True, timeout=180, check=True,
            )
        except FileNotFoundError as exc:
            raise ValueError("Media trimming requires FFmpeg on the server.") from exc
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            raise ValueError("Could not trim this media file.") from exc
        return output.read_bytes(), output.name
