import asyncio
from io import BytesIO
from pathlib import Path

import fitz
import pytest
from docx import Document

from app import document_fidelity as fidelity
from app.config import settings
from app.jobs import EXPIRED_FILE_MESSAGE, JobManager, JobRecord
from app.pdf_tools import protect_pdf
from app.pdf_validation import DAMAGED_PDF_MESSAGE, PASSWORD_PROTECTED_PDF_MESSAGE


def _blank_pdf():
    with fitz.open() as document:
        document.new_page()
        return document.tobytes()


@pytest.mark.parametrize(
    ("runner_name", "data", "expected_error"),
    [
        ("_run_convert", b"%PDF-1.7\nbroken", DAMAGED_PDF_MESSAGE),
        ("_run_compress", protect_pdf(_blank_pdf(), "job-password"), PASSWORD_PROTECTED_PDF_MESSAGE),
    ],
)
def test_job_runners_use_shared_pdf_validation(runner_name, data, expected_error):
    manager = JobManager()
    source = manager.save_upload(data, "source.pdf", "pdf")
    job = JobRecord(job_id="job_validation")
    manager.jobs[job.job_id] = job

    if runner_name == "_run_convert":
        asyncio.run(manager._run_convert(job.job_id, source.file_id, "txt"))
    else:
        asyncio.run(manager._run_compress(job.job_id, source.file_id, "medium", None))

    assert job.status == "failed"
    assert job.error == expected_error


def test_docx_pdf_job_timeout_starts_after_libreoffice_lock(monkeypatch):
    source_doc = Document()
    source_doc.add_paragraph("A queued conversion.")
    source_bytes = BytesIO()
    source_doc.save(source_bytes)

    manager = JobManager()
    source = manager.save_upload(source_bytes.getvalue(), "source.docx", "docx")
    job = JobRecord(job_id="job_queued_libreoffice")
    manager.jobs[job.job_id] = job

    monkeypatch.setattr(settings, "job_timeout_seconds", 0.25)
    monkeypatch.setattr(fidelity.shutil, "which", lambda _: "soffice")

    def fake_run(command, **_kwargs):
        Path(command[-1]).with_suffix(".pdf").write_bytes(_blank_pdf())
        return fidelity.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(fidelity.subprocess, "run", fake_run)
    assert fidelity._LIBREOFFICE_LOCK.acquire(blocking=False)

    async def release_lock_after_queue_delay():
        await asyncio.sleep(0.4)
        fidelity._LIBREOFFICE_LOCK.release()

    async def run_job():
        release_task = asyncio.create_task(release_lock_after_queue_delay())
        try:
            await manager._run_convert(job.job_id, source.file_id, "pdf")
        finally:
            await release_task

    try:
        asyncio.run(run_job())
    finally:
        if fidelity._LIBREOFFICE_LOCK.locked():
            fidelity._LIBREOFFICE_LOCK.release()

    assert job.status == "done"


@pytest.mark.parametrize("runner_name", ["_run_convert", "_run_compress"])
def test_job_runners_report_expired_sources(runner_name):
    manager = JobManager()
    job = JobRecord(job_id="job_expired_source")
    manager.jobs[job.job_id] = job

    if runner_name == "_run_convert":
        asyncio.run(manager._run_convert(job.job_id, "missing-file", "pdf"))
    else:
        asyncio.run(manager._run_compress(job.job_id, "missing-file", "medium", None))

    assert job.status == "failed"
    assert job.error == EXPIRED_FILE_MESSAGE
