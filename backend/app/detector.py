import zipfile
from io import BytesIO

from .text_utils import decode_text


def detect_file_type(data: bytes, filename: str = "") -> str:
    """Detect the real file type from magic bytes, not just the file extension."""
    if not data:
        return "unknown"

    # PDF: %PDF-
    if data.startswith(b"%PDF-"):
        return "pdf"

    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"

    # JPEG: FF D8 FF
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"

    # GIF: GIF87a or GIF89a
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "gif"

    # WEBP: RIFF....WEBP
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"

    # ZIP-based Office formats (DOCX, etc.)
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                names = zf.namelist()
                if any(n.startswith("word/") for n in names):
                    return "docx"
        except zipfile.BadZipFile:
            pass
        return "zip"

    # Text-based formats: decode supported encodings and reject binary content.
    try:
        text = decode_text(data[:4096], allow_truncated=True)
    except (UnicodeDecodeError, ValueError):
        return "unknown"

    stripped = text.lstrip().lower()
    if stripped.startswith("<!doctype html") or stripped.startswith("<html") or (
        "<body" in stripped and "<" in stripped and ">" in stripped
    ):
        return "html"

    # Heuristic for Markdown vs plain text (magic bytes can't distinguish md/txt alone)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in ("md", "markdown"):
        return "md"
    if any(
        line.startswith(("# ", "## ", "### ", "- ", "* ", "```"))
        for line in text.splitlines()[:20]
    ):
        return "md"

    return "txt"
