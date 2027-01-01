import asyncio
import ipaddress
import logging
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .ai_provider import AIProviderError, build_prompt, generate
from .config import settings
from .detector import detect_file_type
from .graph import find_conversion_path, get_options_for_type
from .jobs import EXPIRED_FILE_MESSAGE, JobRecord, job_manager, safe_basename
from .pdf_validation import PDFOpenError, open_pdf_checked
from .pdf_tools import (
    add_page_numbers,
    compare_documents,
    images_to_pdf,
    inspect_file_xray,
    protect_pdf,
    redact_pii_pdf,
    rotate_pdf,
    split_pdf,
    unlock_pdf,
    watermark_pdf,
)
from .text_utils import decode_text

# Simple in-memory per-IP rate limiter
_rate_buckets: dict[str, list[float]] = defaultdict(list)
_background_slots = asyncio.Semaphore(1)
_logger = logging.getLogger("uvicorn.error")
_PROXY_TEST_IPS = frozenset(("198.51.100.10", "203.0.113.20"))


def _contains_proxy_test_ip(value: str | None) -> bool:
    return any(part.strip() in _PROXY_TEST_IPS for part in (value or "").split(","))


def _log_proxy_diagnostic(request: Request) -> None:
    if (
        os.getenv("PROXY_DIAGNOSTICS") != "1"
        or request.method != "POST"
        or request.url.path != "/export"
    ):
        return

    client_host = request.client.host if request.client else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False

    forwarded_for = request.headers.get("x-forwarded-for")
    real_ip = request.headers.get("x-real-ip")
    _logger.info(
        "Proxy diagnostic: client_loopback=%s client_is_test_ip=%s "
        "x_forwarded_for_present=%s x_forwarded_for_is_test_ip=%s "
        "x_real_ip_present=%s x_real_ip_is_test_ip=%s",
        client_is_loopback,
        client_host in _PROXY_TEST_IPS,
        bool(forwarded_for),
        _contains_proxy_test_ip(forwarded_for),
        bool(real_ip),
        _contains_proxy_test_ip(real_ip),
    )


async def _read_limited_upload(
    file: UploadFile,
    *,
    error_detail: str = "File exceeds maximum allowed size.",
) -> bytes:
    limit = settings.max_file_size_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=error_detail)
    return data


async def _cleanup_loop() -> None:
    while True:
        await asyncio.sleep(settings.cleanup_interval_seconds)
        job_manager.cleanup_expired()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    _log_proxy_diagnostic(request)
    if not settings.rate_limit_enabled:
        return await call_next(request)
    # Exempt polling and health endpoints from strict rate limiting
    if request.method == "GET" and (
        request.url.path.startswith("/jobs/") or request.url.path == "/health"
    ):
        return await call_next(request)

    # Uvicorn resolves forwarded addresses only from configured trusted proxies.
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = [t for t in _rate_buckets[client_ip] if now - t < 60]
    if len(window) >= settings.rate_limit_per_minute:
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Try again in a minute."})
    window.append(now)
    _rate_buckets[client_ip] = window
    return await call_next(request)


class ConvertRequest(BaseModel):
    file_id: str
    to: str


class CompressRequest(BaseModel):
    file_id: str
    level: str = "medium"
    target_kb: int | None = None


class AIRequest(BaseModel):
    provider: str = "gemini"
    action: str
    text: str
    options: dict[str, Any] | None = None


class ExportRequest(BaseModel):
    name: str = "document"
    content: str
    format: str = "pdf"  # pdf | docx | md | txt


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/analyze")
async def analyze_file(file: UploadFile = File(...)):
    data = await _read_limited_upload(file)
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Empty file.")

    filename = safe_basename(file.filename, "uploaded_file")
    file_type = detect_file_type(data, filename)
    if file_type == "unknown":
        raise HTTPException(status_code=415, detail="Unsupported or unrecognized file type.")
    if file_type == "pdf":
        try:
            with open_pdf_checked(data, allow_encrypted=True):
                pass
        except PDFOpenError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    saved = job_manager.save_upload(data, filename, file_type)
    return {
        "file_id": saved.file_id,
        "name": saved.name,
        "type": saved.file_type,
        "size_bytes": saved.size_bytes,
        "options": get_options_for_type(saved.file_type),
        "xray": inspect_file_xray(data, saved.file_type),
    }


@app.post("/convert")
async def start_convert(req: ConvertRequest):
    src = job_manager.get_file(req.file_id)
    if not src:
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    if src.file_type == "pdf":
        _validate_saved_pdf(src.path)
    if not find_conversion_path(src.file_type, req.to):
        raise HTTPException(status_code=400, detail=f"Cannot convert {src.file_type} to {req.to}.")
    job = job_manager.create_convert_job(req.file_id, req.to)
    return {"job_id": job.job_id, "status": job.status}


@app.post("/compress")
async def start_compress(req: CompressRequest):
    src = job_manager.get_file(req.file_id)
    if not src:
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    if src.file_type == "pdf":
        _validate_saved_pdf(src.path)
    job = job_manager.create_compress_job(req.file_id, req.level, req.target_kb)
    return {"job_id": job.job_id, "status": job.status}


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    data = job_manager.get_job_dict(job_id)
    if not data:
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    return data


@app.get("/download/{job_id}")
async def download_job(job_id: str):
    job = job_manager.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    if job.status != "done":
        raise HTTPException(status_code=404, detail="Result is not ready yet.")
    if not job.result_path or not os.path.exists(job.result_path):
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    return FileResponse(path=job.result_path, filename=job.result_name)


@app.get("/files/{file_id}/download")
async def download_uploaded_file(file_id: str):
    src = job_manager.get_file(file_id)
    if not src or not os.path.exists(src.path):
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    return FileResponse(path=src.path, filename=src.name)


@app.get("/files/{file_id}/pdf-page/{page}")
async def view_pdf_page(file_id: str, page: int, zoom: float = 1.0):
    from fastapi.responses import Response
    from .media_workflows import render_pdf_page

    src = job_manager.get_file(file_id)
    if not src or not os.path.exists(src.path):
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    if src.file_type != "pdf":
        raise HTTPException(status_code=415, detail="Choose a PDF file.")
    try:
        image, count = await asyncio.to_thread(render_pdf_page, src.path, page, zoom)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(image, media_type="image/png", headers={"X-Page-Count": str(count)})


@app.get("/files/{file_id}/text")
async def get_file_text(file_id: str):
    src = job_manager.get_file(file_id)
    if not src or not os.path.exists(src.path):
        raise HTTPException(status_code=404, detail=EXPIRED_FILE_MESSAGE)
    with open(src.path, "rb") as f:
        data = f.read()
    try:
        if src.file_type == "txt":
            return {"text": decode_text(data)}
        from .converters import convert_file
        txt_bytes = convert_file(data, src.file_type, "txt")
        return {"text": txt_bytes.decode("utf-8")}
    except PDFOpenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cannot extract text from {src.file_type}: {exc}") from exc


@app.post("/ai")
async def ai_assist(req: AIRequest, x_ai_key: str | None = Header(default=None)):
    # Never log x_ai_key
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")
    try:
        prompt = build_prompt(req.action, req.text, req.options)
        result = await generate(prompt, x_ai_key or "", req.provider)
        return {"result": result}
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/export")
async def export_document(req: ExportRequest):
    import uuid
    from .converters import convert_file
    from .jobs import JobRecord

    fmt = req.format.lower().strip()
    if fmt not in ("pdf", "docx", "md", "txt", "html"):
        raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")

    raw_bytes = req.content.encode("utf-8")
    out_bytes = raw_bytes if fmt == "md" else convert_file(raw_bytes, "md", fmt)

    filename = safe_basename(req.name, "document")
    base = filename.rsplit(".", 1)[0] if "." in filename else filename
    base = safe_basename(base, "document")
    out_name = f"{base}.{fmt}"
    job_id = f"job_{uuid.uuid4().hex[:10]}"
    out_path = os.path.join(settings.storage_dir, f"{job_id}_{out_name}")
    with open(out_path, "wb") as f:
        f.write(out_bytes)

    job_manager.jobs[job_id] = JobRecord(
        job_id=job_id,
        status="done",
        progress=100,
        result_path=out_path,
        result_name=out_name,
        result_size_bytes=len(out_bytes),
    )
    return {
        "download_url": f"/download/{job_id}",
        "name": out_name,
        "size_bytes": len(out_bytes),
    }


@app.post("/merge")
async def merge_pdfs(files: list[UploadFile] = File(...)):
    import fitz
    import uuid

    if len(files) < 2:
        raise HTTPException(status_code=400, detail="Upload at least 2 PDF files to merge.")

    merged = fitz.open()
    for f in files:
        filename = safe_basename(f.filename, "uploaded file")
        data = await _read_limited_upload(
            f,
            error_detail=f"{filename} exceeds 100 MB limit.",
        )
        if detect_file_type(data, filename) != "pdf":
            raise HTTPException(status_code=415, detail=f"{filename} is not a valid PDF.")
        try:
            with open_pdf_checked(data) as src:
                merged.insert_pdf(src)
        except PDFOpenError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    out_bytes = merged.tobytes(garbage=3, deflate=True)
    merged.close()

    job_id = f"job_{uuid.uuid4().hex[:10]}"
    out_name = "merged.pdf"
    out_path = os.path.join(settings.storage_dir, f"{job_id}_{out_name}")
    with open(out_path, "wb") as out_f:
        out_f.write(out_bytes)

    from .jobs import JobRecord
    job_manager.jobs[job_id] = JobRecord(
        job_id=job_id,
        status="done",
        progress=100,
        result_path=out_path,
        result_name=out_name,
        result_size_bytes=len(out_bytes),
    )
    return {
        "job_id": job_id,
        "status": "done",
        "result": {
            "download_url": f"/download/{job_id}",
            "name": out_name,
            "size_bytes": len(out_bytes),
        },
    }


def _store_ready_result(out_bytes: bytes, out_name: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    import uuid

    out_name = safe_basename(out_name, "result")
    job_id = f"job_{uuid.uuid4().hex[:10]}"
    out_path = os.path.join(settings.storage_dir, f"{job_id}_{out_name}")
    with open(out_path, "wb") as f:
        f.write(out_bytes)
    job_manager.jobs[job_id] = JobRecord(
        job_id=job_id,
        status="done",
        progress=100,
        result_path=out_path,
        result_name=out_name,
        result_size_bytes=len(out_bytes),
    )
    res: dict[str, Any] = {
        "job_id": job_id,
        "status": "done",
        "result": {
            "download_url": f"/download/{job_id}",
            "name": out_name,
            "size_bytes": len(out_bytes),
        },
    }
    if extra:
        res["stats"] = extra
    return res


def _validate_saved_pdf(path: str) -> None:
    with open(path, "rb") as source:
        data = source.read()
    try:
        with open_pdf_checked(data):
            pass
    except PDFOpenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _read_pdf_upload(
    file: UploadFile,
    *,
    allow_encrypted: bool = False,
) -> tuple[bytes, str]:
    data = await _read_limited_upload(file, error_detail="File exceeds 100 MB limit.")
    filename = safe_basename(file.filename, "document.pdf")
    if detect_file_type(data, filename) != "pdf":
        raise HTTPException(status_code=415, detail="Please upload a valid PDF file.")
    try:
        with open_pdf_checked(data, allow_encrypted=allow_encrypted):
            pass
    except PDFOpenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    base = filename.rsplit(".", 1)[0] if "." in filename else filename
    base = safe_basename(base, "document")
    return data, base


@app.post("/pdf/split")
async def api_split_pdf(file: UploadFile = File(...), pages: str = Form("all")):
    data, base = await _read_pdf_upload(file)
    try:
        out_bytes, default_name = split_pdf(data, pages)
        out_name = f"{base}_{default_name}"
        return _store_ready_result(out_bytes, out_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/pdf/rotate")
async def api_rotate_pdf(file: UploadFile = File(...), angle: int = Form(90), pages: str = Form("all")):
    data, base = await _read_pdf_upload(file)
    try:
        out_bytes = rotate_pdf(data, angle=angle, pages_spec=pages)
        return _store_ready_result(out_bytes, f"{base}_rotated.pdf")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/pdf/watermark")
async def api_watermark_pdf(file: UploadFile = File(...), text: str = Form("CONFIDENTIAL"), opacity: float = Form(0.22)):
    data, base = await _read_pdf_upload(file)
    out_bytes = watermark_pdf(data, text=text, opacity=opacity)
    return _store_ready_result(out_bytes, f"{base}_watermarked.pdf")


@app.post("/pdf/page-numbers")
async def api_page_numbers(file: UploadFile = File(...), start_from: int = Form(1)):
    data, base = await _read_pdf_upload(file)
    out_bytes = add_page_numbers(data, start_from=start_from)
    return _store_ready_result(out_bytes, f"{base}_numbered.pdf")


@app.post("/pdf/protect")
async def api_protect_pdf(file: UploadFile = File(...), password: str = Form(...)):
    data, base = await _read_pdf_upload(file)
    try:
        out_bytes = protect_pdf(data, password)
        return _store_ready_result(out_bytes, f"{base}_protected.pdf")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/pdf/unlock")
async def api_unlock_pdf(file: UploadFile = File(...), password: str = Form(...)):
    data, base = await _read_pdf_upload(file, allow_encrypted=True)
    try:
        out_bytes = unlock_pdf(data, password)
        return _store_ready_result(out_bytes, f"{base}_unlocked.pdf")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/pdf/redact-pii")
async def api_redact_pii(
    file: UploadFile = File(...),
    strip_metadata: bool = Form(True),
    custom_terms: str = Form(""),
    allow_unchecked_images: bool = Form(False),
):
    data, base = await _read_pdf_upload(file)
    terms = [t.strip() for t in custom_terms.split(",") if t.strip()]
    try:
        out_bytes, stats = await asyncio.to_thread(
            redact_pii_pdf,
            data,
            strip_metadata=strip_metadata,
            custom_terms=terms,
            allow_unchecked_images=allow_unchecked_images,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result = _store_ready_result(out_bytes, f"{base}_redacted.pdf", extra=stats)
    if stats["image_pages"]:
        result["result"]["warning"] = (
            f"{stats['image_pages']} page(s) contain images. Image text may have been missed, "
            "even if OCR ran successfully. Check every page before sharing."
        )
    return result


@app.post("/images-to-pdf")
async def api_images_to_pdf(files: list[UploadFile] = File(...)):
    raw_list: list[bytes] = []
    for f in files:
        filename = safe_basename(f.filename, "uploaded file")
        data = await _read_limited_upload(
            f,
            error_detail=f"{filename} exceeds 100 MB limit.",
        )
        ftype = detect_file_type(data, filename)
        if ftype not in ("png", "jpg", "webp", "gif"):
            raise HTTPException(status_code=415, detail=f"{filename} is not a supported image.")
        raw_list.append(data)
    out_bytes = images_to_pdf(raw_list)
    return _store_ready_result(out_bytes, "images_bundle.pdf")


@app.post("/pdf/compare")
async def api_compare_documents(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    data_a = await _read_limited_upload(file_a)
    data_b = await _read_limited_upload(file_b)
    type_a = detect_file_type(data_a, safe_basename(file_a.filename))
    type_b = detect_file_type(data_b, safe_basename(file_b.filename))
    if type_a == "unknown" or type_b == "unknown":
        raise HTTPException(status_code=415, detail="Unsupported file type for comparison.")
    try:
        if type_a == "pdf":
            with open_pdf_checked(data_a):
                pass
        if type_b == "pdf":
            with open_pdf_checked(data_b):
                pass
        return compare_documents(data_a, type_a, data_b, type_b)
    except PDFOpenError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Comparison failed: {exc}") from exc


@app.post("/pdf/pages/preview")
async def preview_pdf_pages(file: UploadFile = File(...)):
    from .media_workflows import pdf_previews

    data, _ = await _read_pdf_upload(file)
    try:
        return {"pages": await asyncio.to_thread(pdf_previews, data)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/pdf/pages/arrange")
async def arrange_pdf_pages(file: UploadFile = File(...), order: str = Form(...)):
    from .media_workflows import arrange_pdf

    data, base = await _read_pdf_upload(file)
    try:
        output = await asyncio.to_thread(arrange_pdf, data, order)
        return _store_ready_result(output, f"{base}_pages.pdf")
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid page selection.") from exc


@app.post("/media/ocr")
async def ocr_file(file: UploadFile = File(...)):
    from .media_workflows import ocr_markdown

    data = await _read_limited_upload(file, error_detail="File exceeds 100 MB limit.")
    try:
        text = await asyncio.to_thread(
            ocr_markdown,
            data,
            safe_basename(file.filename, "uploaded_file"),
        )
        return {"markdown": text}
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/media/background")
async def remove_image_background(file: UploadFile = File(...)):
    from fastapi.responses import Response
    from .background import remove_background

    if _background_slots.locked():
        raise HTTPException(status_code=503, detail="Background removal is busy. Try again shortly.")
    async with _background_slots:
        data = await _read_limited_upload(file, error_detail="File exceeds 100 MB limit.")
        try:
            output = await asyncio.to_thread(remove_background, data)
            return Response(content=output, media_type="image/png")
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/media/trim")
async def trim_media_file(file: UploadFile = File(...), start: float = Form(...), end: float = Form(...)):
    from .media_workflows import trim_media

    data = await _read_limited_upload(file, error_detail="File exceeds 100 MB limit.")
    media_type = file.content_type or ""
    if not media_type.startswith(("audio/", "video/")):
        raise HTTPException(status_code=415, detail="Choose an audio or video file.")
    try:
        output, name = await asyncio.to_thread(trim_media, data, start, end, media_type.startswith("video/"))
        return _store_ready_result(output, name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# Serve the built frontend from the same origin (keep last so API routes win).
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
