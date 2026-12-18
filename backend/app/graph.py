from collections import deque

FORMAT_LABELS: dict[str, str] = {
    "pdf": "PDF",
    "docx": "Word",
    "md": "Markdown",
    "txt": "Text",
    "html": "HTML",
    "png": "PNG (Page 1)",
    "zip": "All Pages (ZIP)",
    "jpg": "JPEG Image",
    "webp": "WebP Image",
}

# Directed edges: source_format -> list of target_formats
CONVERSION_EDGES: dict[str, list[str]] = {
    "pdf": ["docx", "txt", "md", "html", "png", "zip"],
    "docx": ["md", "txt", "html", "pdf"],
    "md": ["html", "txt", "docx", "pdf"],
    "html": ["md", "txt", "pdf", "docx"],
    "txt": ["md", "html", "pdf", "docx"],
    "png": ["jpg", "webp", "pdf"],
    "jpg": ["png", "webp", "pdf"],
    "webp": ["png", "jpg", "pdf"],
    "gif": ["png", "jpg", "webp", "pdf"],
}

COMPRESSIBLE_TYPES = {"pdf", "png", "jpg", "webp"}
EDITABLE_TYPES = {"pdf", "docx", "md", "txt", "html"}


def find_conversion_path(src: str, dst: str, max_steps: int = 2) -> list[str] | None:
    """Find shortest conversion path from src to dst within max_steps."""
    if src == dst:
        return None
    queue: deque[list[str]] = deque([[src]])
    visited = {src}
    while queue:
        path = queue.popleft()
        if len(path) - 1 >= max_steps:
            continue
        current = path[-1]
        for nxt in CONVERSION_EDGES.get(current, []):
            if nxt == dst:
                return path + [nxt]
            if nxt not in visited:
                visited.add(nxt)
                queue.append(path + [nxt])
    return None


def get_options_for_type(file_type: str) -> list[dict[str, str]]:
    """Return all reachable conversion targets (up to 2 steps) plus applicable actions."""
    reachable: list[str] = []
    seen = {file_type}
    queue: deque[tuple[str, int]] = deque([(file_type, 0)])

    while queue:
        current, depth = queue.popleft()
        if depth >= 2:
            continue
        for nxt in CONVERSION_EDGES.get(current, []):
            if nxt not in seen:
                seen.add(nxt)
                reachable.append(nxt)
                queue.append((nxt, depth + 1))

    options: list[dict[str, str]] = [
        {
            "id": fmt,
            "label": FORMAT_LABELS.get(fmt, fmt.upper()),
            "kind": "convert",
        }
        for fmt in reachable
    ]

    if file_type in COMPRESSIBLE_TYPES:
        options.append({"id": "compress", "label": "Compress", "kind": "action"})
    if file_type in EDITABLE_TYPES:
        options.append({"id": "edit", "label": "Edit", "kind": "action"})

    return options
