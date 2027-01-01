import asyncio

import fitz
import pytest

from app.jobs import JobManager, JobRecord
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
