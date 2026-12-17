import asyncio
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
from .jobs import JobRecord, job_manager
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

# Simple in-memory per-IP rate limiter
_rate_buckets: dict[str, list[float]] = defaultdict(list)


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
    if not settings.rate_limit_enabled:
        return await call_next(request)
    # Exempt polling and health endpoints from strict rate limiting
    if request.method == "GET" and (
        request.url.path.startswith("/jobs/") or request.url.path == "/health"
    ):
        return await call_next(request)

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
    data = await file.read()
    if len(data) > settings.max_file_size_bytes:
        raise HTTPException(status_code=413, detail="File exceeds maximum allowed size.")
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Empty file.")

    filename = file.filename or "uploaded_file"
    file_type = detect_file_type(data, filename)
    if file_type == "unknown":
        raise HTTPException(status_code=415, detail="Unsupported or unrecognized file type.")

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
        raise HTTPException(status_code=404, detail="File not found or expired.")
    if not find_conversion_path(src.file_type, req.to):
        raise HTTPException(status_code=400, detail=f"Cannot convert {src.file_type} to {req.to}.")
    job = job_manager.create_convert_job(req.file_id, req.to)
    return {"job_id": job.job_id, "status": job.status}


@app.post("/compress")
async def start_compress(req: CompressRequest):
    src = job_manager.get_file(req.file_id)
    if not src:
        raise HTTPException(status_code=404, detail="File not found or expired.")
    job = job_manager.create_compress_job(req.file_id, req.level, req.target_kb)
    return {"job_id": job.job_id, "status": job.status}


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    data = job_manager.get_job_dict(job_id)
    if not data:
        raise HTTPException(status_code=404, detail="Job not found or expired.")
    return data


@app.get("/download/{job_id}")
async def download_job(job_id: str):
    job = job_manager.jobs.get(job_id)
    if not job or job.status != "done" or not job.result_path or not os.path.exists(job.result_path):
        raise HTTPException(status_code=404, detail="Result not ready or expired.")
    return FileResponse(path=job.result_path, filename=job.result_name)


@app.get("/files/{file_id}/text")
async def get_file_text(file_id: str):
    src = job_manager.get_file(file_id)
    if not src or not os.path.exists(src.path):
        raise HTTPException(status_code=404, detail="File not found or expired.")
    with open(src.path, "rb") as f:
        data = f.read()
    if src.file_type == "txt":
        return {"text": data.decode("utf-8", errors="replace")}
    from .converters import convert_file
    try:
        txt_bytes = convert_file(data, src.file_type, "txt")
        return {"text": txt_bytes.decode("utf-8", errors="replace")}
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

    base = req.name.rsplit(".", 1)[0] if "." in req.name else (req.name or "document")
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
        data = await f.read()
        if len(data) > settings.max_file_size_bytes:
            raise HTTPException(status_code=413, detail=f"{f.filename} exceeds 100 MB limit.")
        if detect_file_type(data, f.filename or "") != "pdf":
            raise HTTPException(status_code=415, detail=f"{f.filename} is not a valid PDF.")
        with fitz.open(stream=data, filetype="pdf") as src:
            merged.insert_pdf(src)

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


async def _read_pdf_upload(file: UploadFile) -> tuple[bytes, str]:
    data = await file.read()
    if len(data) > settings.max_file_size_bytes:
        raise HTTPException(status_code=413, detail="File exceeds 100 MB limit.")
    if detect_file_type(data, file.filename or "") != "pdf":
        raise HTTPException(status_code=415, detail="Please upload a valid PDF file.")
    base = (file.filename or "document").rsplit(".", 1)[0]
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
    data, base = await _read_pdf_upload(file)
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
):
    data, base = await _read_pdf_upload(file)
    terms = [t.strip() for t in custom_terms.split(",") if t.strip()]
    out_bytes, stats = redact_pii_pdf(data, strip_metadata=strip_metadata, custom_terms=terms)
    return _store_ready_result(out_bytes, f"{base}_redacted.pdf", extra=stats)


@app.post("/images-to-pdf")
async def api_images_to_pdf(files: list[UploadFile] = File(...)):
    raw_list: list[bytes] = []
    for f in files:
        data = await f.read()
        if len(data) > settings.max_file_size_bytes:
            raise HTTPException(status_code=413, detail=f"{f.filename} exceeds 100 MB limit.")
        ftype = detect_file_type(data, f.filename or "")
        if ftype not in ("png", "jpg", "webp", "gif"):
            raise HTTPException(status_code=415, detail=f"{f.filename} is not a supported image.")
        raw_list.append(data)
    out_bytes = images_to_pdf(raw_list)
    return _store_ready_result(out_bytes, "images_bundle.pdf")


@app.post("/pdf/compare")
async def api_compare_documents(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    data_a = await file_a.read()
    data_b = await file_b.read()
    type_a = detect_file_type(data_a, file_a.filename or "")
    type_b = detect_file_type(data_b, file_b.filename or "")
    if type_a == "unknown" or type_b == "unknown":
        raise HTTPException(status_code=415, detail="Unsupported file type for comparison.")
    try:
        return compare_documents(data_a, type_a, data_b, type_b)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Comparison failed: {exc}") from exc


# Serve the built frontend from the same origin (keep last so API routes win).
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
