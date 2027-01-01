import os
import time
import uuid
import asyncio
from dataclasses import dataclass, field
from typing import Any

from .config import settings
from .converters import convert_file
from .compressor import compress_file
from .pdf_validation import open_pdf_checked


EXPIRED_FILE_MESSAGE = "File expired, please upload again."


async def _convert_with_timeout(
    data: bytes,
    src_type: str,
    dst_type: str,
    warning_callback,
    timeout: float,
) -> bytes:
    if (src_type, dst_type) != ("docx", "pdf"):
        return await asyncio.wait_for(
            asyncio.to_thread(
                convert_file,
                data,
                src_type,
                dst_type,
                warning_callback=warning_callback,
            ),
            timeout=timeout,
        )

    loop = asyncio.get_running_loop()
    processing_started = asyncio.Event()
    conversion_task = asyncio.create_task(
        asyncio.to_thread(
            convert_file,
            data,
            src_type,
            dst_type,
            warning_callback=warning_callback,
            processing_started_callback=lambda: loop.call_soon_threadsafe(processing_started.set),
        )
    )
    started_task = asyncio.create_task(processing_started.wait())
    try:
        done, _ = await asyncio.wait(
            (conversion_task, started_task),
            return_when=asyncio.FIRST_COMPLETED,
        )
        if conversion_task in done:
            return await conversion_task
        return await asyncio.wait_for(conversion_task, timeout=timeout)
    finally:
        started_task.cancel()
        await asyncio.gather(started_task, return_exceptions=True)


def safe_basename(name: str | None, default: str = "file") -> str:
    basename = (name or default).replace("\\", "/").rsplit("/", 1)[-1]
    basename = "".join(char for char in basename if char.isprintable()).strip()
    return basename if basename not in ("", ".", "..") else default


@dataclass
class StoredFile:
    file_id: str
    name: str
    file_type: str
    size_bytes: int
    path: str
    created_at: float = field(default_factory=time.time)


@dataclass
class JobRecord:
    job_id: str
    status: str = "queued"  # queued | running | done | failed
    progress: int = 0
    result_path: str | None = None
    result_name: str | None = None
    result_size_bytes: int | None = None
    warning: str | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)


class JobManager:
    def __init__(self) -> None:
        self.files: dict[str, StoredFile] = {}
        self.jobs: dict[str, JobRecord] = {}

    def save_upload(self, data: bytes, name: str, file_type: str) -> StoredFile:
        file_id = uuid.uuid4().hex[:12]
        name = safe_basename(name, "uploaded_file")
        path = os.path.join(settings.storage_dir, f"{file_id}_{name}")
        with open(path, "wb") as f:
            f.write(data)
        record = StoredFile(
            file_id=file_id,
            name=name,
            file_type=file_type,
            size_bytes=len(data),
            path=path,
        )
        self.files[file_id] = record
        return record

    def get_file(self, file_id: str) -> StoredFile | None:
        return self.files.get(file_id)

    def create_convert_job(self, file_id: str, target_type: str) -> JobRecord:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        job = JobRecord(job_id=job_id)
        self.jobs[job_id] = job
        asyncio.create_task(self._run_convert(job_id, file_id, target_type))
        return job

    def create_compress_job(self, file_id: str, level: str, target_kb: int | None) -> JobRecord:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        job = JobRecord(job_id=job_id)
        self.jobs[job_id] = job
        asyncio.create_task(self._run_compress(job_id, file_id, level, target_kb))
        return job

    async def _run_convert(self, job_id: str, file_id: str, target_type: str) -> None:
        job = self.jobs[job_id]
        src = self.files.get(file_id)
        if not src:
            job.status = "failed"
            job.error = EXPIRED_FILE_MESSAGE
            return
        try:
            job.status = "running"
            job.progress = 30
            with open(src.path, "rb") as f:
                data = f.read()
            if src.file_type == "pdf":
                with open_pdf_checked(data):
                    pass
            warnings = []
            out_bytes = await _convert_with_timeout(
                data,
                src.file_type,
                target_type,
                warnings.append,
                settings.job_timeout_seconds,
            )
            job.warning = warnings[0] if warnings else None
            base = src.name.rsplit(".", 1)[0] if "." in src.name else src.name
            out_name = f"{base}.{target_type}"
            out_path = os.path.join(settings.storage_dir, f"{job_id}_{out_name}")
            with open(out_path, "wb") as f:
                f.write(out_bytes)
            job.result_path = out_path
            job.result_name = out_name
            job.result_size_bytes = len(out_bytes)
            job.progress = 100
            job.status = "done"
        except asyncio.TimeoutError:
            job.status = "failed"
            job.error = f"Conversion timed out after {int(settings.job_timeout_seconds)} seconds"
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)

    async def _run_compress(self, job_id: str, file_id: str, level: str, target_kb: int | None) -> None:
        job = self.jobs[job_id]
        src = self.files.get(file_id)
        if not src:
            job.status = "failed"
            job.error = EXPIRED_FILE_MESSAGE
            return
        try:
            job.status = "running"
            job.progress = 30
            with open(src.path, "rb") as f:
                data = f.read()
            if src.file_type == "pdf":
                with open_pdf_checked(data):
                    pass
            out_bytes = await asyncio.wait_for(
                asyncio.to_thread(compress_file, data, src.file_type, level, target_kb),
                timeout=settings.job_timeout_seconds,
            )
            if target_kb is not None and len(out_bytes) > target_kb * 1024:
                job.warning = (
                    f"Target size of {target_kb} KB could not be reached; "
                    f"the output is {len(out_bytes) / 1024:.1f} KB."
                )
            out_name = f"compressed_{src.name}"
            out_path = os.path.join(settings.storage_dir, f"{job_id}_{out_name}")
            with open(out_path, "wb") as f:
                f.write(out_bytes)
            job.result_path = out_path
            job.result_name = out_name
            job.result_size_bytes = len(out_bytes)
            job.progress = 100
            job.status = "done"
        except asyncio.TimeoutError:
            job.status = "failed"
            job.error = f"Compression timed out after {int(settings.job_timeout_seconds)} seconds"
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)

    def get_job_dict(self, job_id: str) -> dict[str, Any] | None:
        job = self.jobs.get(job_id)
        if not job:
            return None
        result = None
        if job.status == "done" and job.result_name is not None:
            result = {
                "download_url": f"/download/{job.job_id}",
                "name": job.result_name,
                "size_bytes": job.result_size_bytes,
            }
            if job.warning:
                result["warning"] = job.warning
        return {
            "job_id": job.job_id,
            "status": job.status,
            "progress": job.progress,
            "result": result,
            "error": job.error,
        }

    def cleanup_expired(self) -> int:
        now = time.time()
        removed = 0
        for fid in list(self.files.keys()):
            rec = self.files[fid]
            if now - rec.created_at > settings.file_ttl_seconds:
                if os.path.exists(rec.path):
                    os.remove(rec.path)
                del self.files[fid]
                removed += 1
        for jid in list(self.jobs.keys()):
            job = self.jobs[jid]
            if now - job.created_at > settings.file_ttl_seconds:
                if job.result_path and os.path.exists(job.result_path):
                    os.remove(job.result_path)
                del self.jobs[jid]
                removed += 1
        return removed


job_manager = JobManager()
