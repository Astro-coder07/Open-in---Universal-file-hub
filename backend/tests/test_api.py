import asyncio
from io import BytesIO
import logging
from pathlib import Path
import shutil
import threading
from unittest.mock import AsyncMock, patch
import time

import pytest
from fastapi import HTTPException, Request, Response
from fastapi.testclient import TestClient
import fitz
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app import main as main_module
from app.config import settings
from app.main import app
from app.jobs import job_manager
from app.pdf_tools import redact_pii_pdf
from app.pdf_tools import protect_pdf
from app.pdf_validation import (
    DAMAGED_PDF_MESSAGE,
    PASSWORD_PROTECTED_PDF_MESSAGE,
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _make_png_bytes(width: int = 200, height: int = 200) -> bytes:
    img = Image.new("RGB", (width, height), color=(120, 180, 240))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _wait_for_job(client: TestClient, job_id: str) -> dict:
    for _ in range(200):
        res = client.get(f"/jobs/{job_id}")
        assert res.status_code == 200
        data = res.json()
        if data["status"] == "failed":
            raise AssertionError(f"Job failed: {data.get('error')}")
        if data["status"] == "done":
            return data
        time.sleep(0.05)
    raise AssertionError("Job timed out after 10 seconds")


def test_health(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_rate_limit_uses_client_address_not_raw_forwarded_header(monkeypatch):
    from collections import defaultdict

    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    monkeypatch.setattr(main_module, "_rate_buckets", defaultdict(list))

    async def request_from(client_ip, forwarded_for):
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/test",
            "raw_path": b"/test",
            "query_string": b"",
            "headers": [(b"x-forwarded-for", forwarded_for.encode("ascii"))],
            "server": ("testserver", 80),
            "client": (client_ip, 12345),
            "root_path": "",
        }

        async def call_next(_request):
            return Response(status_code=204)

        return await main_module.rate_limit_middleware(Request(scope), call_next)

    first = asyncio.run(request_from("198.51.100.10", "203.0.113.1"))
    spoofed = asyncio.run(request_from("198.51.100.10", "203.0.113.2"))
    other_client = asyncio.run(request_from("198.51.100.11", "203.0.113.1"))

    assert first.status_code == 204
    assert spoofed.status_code == 429
    assert other_client.status_code == 204


def test_rate_limit_uses_client_from_trusted_proxy_chain(monkeypatch):
    from collections import defaultdict

    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    monkeypatch.setattr(main_module, "_rate_buckets", defaultdict(list))

    async def request_from(forwarded_for):
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/test",
            "raw_path": b"/test",
            "query_string": b"",
            "headers": [(b"x-forwarded-for", forwarded_for.encode("ascii"))],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        }

        async def app(scope, receive, send):
            async def call_next(_request):
                return Response(status_code=204)

            response = await main_module.rate_limit_middleware(
                Request(scope, receive), call_next
            )
            await response(scope, receive, send)

        messages = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            messages.append(message)

        proxy_app = ProxyHeadersMiddleware(app, trusted_hosts="127.0.0.1")
        await proxy_app(scope, receive, send)
        return messages[0]["status"]

    first_client = asyncio.run(request_from("198.51.100.10, 203.0.113.1"))
    second_client = asyncio.run(request_from("198.51.100.10, 203.0.113.2"))
    repeated_client = asyncio.run(request_from("198.51.100.11, 203.0.113.1"))

    assert first_client == 204
    assert second_client == 204
    assert repeated_client == 429


def test_proxy_diagnostics_are_opt_in_and_do_not_log_ip_values(caplog, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setenv("PROXY_DIAGNOSTICS", "1")
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/export",
        "raw_path": b"/export",
        "query_string": b"",
        "headers": [
            (b"x-forwarded-for", b"198.51.100.10"),
            (b"x-real-ip", b"203.0.113.20"),
        ],
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
        "root_path": "",
    }

    async def call_next(_request):
        return Response(status_code=204)

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        asyncio.run(main_module.rate_limit_middleware(Request(scope), call_next))

    assert "client_loopback=True" in caplog.text
    assert "x_forwarded_for_present=True" in caplog.text
    assert "x_forwarded_for_is_test_ip=True" in caplog.text
    assert "x_real_ip_is_test_ip=True" in caplog.text
    assert "198.51.100.10" not in caplog.text
    assert "203.0.113.20" not in caplog.text

    caplog.clear()
    monkeypatch.delenv("PROXY_DIAGNOSTICS")
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        asyncio.run(main_module.rate_limit_middleware(Request(scope), call_next))
    assert "Proxy diagnostic:" not in caplog.text


def test_missing_files_and_jobs_offer_reupload_message(client: TestClient):
    responses = [
        client.post("/convert", json={"file_id": "missing", "to": "pdf"}),
        client.post("/compress", json={"file_id": "missing"}),
        client.get("/jobs/missing"),
        client.get("/download/missing"),
        client.get("/files/missing/download"),
        client.get("/files/missing/pdf-page/1"),
        client.get("/files/missing/text"),
    ]

    assert all(response.status_code == 404 for response in responses)
    assert all(
        response.json()["detail"] == "File expired, please upload again."
        for response in responses
    )


def test_analyze_detects_magic_bytes_over_extension(client: TestClient):
    png_bytes = _make_png_bytes()
    # Upload PNG bytes with a misleading .txt extension
    res = client.post("/analyze", files={"file": ("misleading.txt", png_bytes, "text/plain")})
    assert res.status_code == 200
    body = res.json()
    assert body["type"] == "png"
    option_ids = {o["id"] for o in body["options"]}
    assert "jpg" in option_ids
    assert "pdf" in option_ids
    assert "compress" in option_ids


def test_convert_markdown_to_html_and_download(client: TestClient):
    md_bytes = b"# Hello Open In\n\nThis is a **test**."
    res = client.post("/analyze", files={"file": ("notes.md", md_bytes, "text/markdown")})
    assert res.status_code == 200
    file_id = res.json()["file_id"]

    conv = client.post("/convert", json={"file_id": file_id, "to": "html"})
    assert conv.status_code == 200
    job_id = conv.json()["job_id"]

    job = _wait_for_job(client, job_id)
    assert job["status"] == "done"
    assert job["result"]["name"] == "notes.html"

    dl = client.get(job["result"]["download_url"])
    assert dl.status_code == 200
    assert b"<h1>Hello Open In</h1>" in dl.content


def test_docx_pdf_fallback_warning_is_returned_to_user(client: TestClient):
    source = Document()
    source.add_paragraph("A Word document.")
    source_bytes = BytesIO()
    source.save(source_bytes)
    uploaded = client.post(
        "/analyze",
        files={"file": ("notes.docx", source_bytes.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert uploaded.status_code == 200
    file_id = uploaded.json()["file_id"]

    warning = "Fallback PDF layout may differ."

    def fake_convert(
        _data,
        _src_type,
        _dst_type,
        *,
        warning_callback=None,
        processing_started_callback=None,
    ):
        if processing_started_callback:
            processing_started_callback()
        warning_callback(warning)
        return _make_sample_pdf_bytes(["Converted document"])

    with patch("app.jobs.convert_file", side_effect=fake_convert):
        started = client.post("/convert", json={"file_id": file_id, "to": "pdf"})
        assert started.status_code == 200
        job = _wait_for_job(client, started.json()["job_id"])

    assert job["result"]["warning"] == warning


def test_compress_image_target_kb(client: TestClient):
    png_bytes = _make_png_bytes(400, 400)
    res = client.post("/analyze", files={"file": ("photo.png", png_bytes, "image/png")})
    assert res.status_code == 200
    file_id = res.json()["file_id"]

    comp = client.post("/compress", json={"file_id": file_id, "level": "medium", "target_kb": 10})
    assert comp.status_code == 200
    job = _wait_for_job(client, comp.json()["job_id"])
    assert job["status"] == "done"
    assert job["result"]["size_bytes"] <= 10 * 1024


def test_compress_job_reports_when_target_is_not_reached(client: TestClient):
    png_bytes = _make_png_bytes(20, 20)
    uploaded = client.post("/analyze", files={"file": ("tiny.png", png_bytes, "image/png")})
    assert uploaded.status_code == 200
    file_id = uploaded.json()["file_id"]

    with patch("app.jobs.compress_file", return_value=b"x" * 2048):
        started = client.post("/compress", json={"file_id": file_id, "level": "high", "target_kb": 1})
        assert started.status_code == 200
        job = _wait_for_job(client, started.json()["job_id"])

    assert "Target size of 1 KB could not be reached" in job["result"]["warning"]


def test_ai_missing_key_returns_401(client: TestClient):
    res = client.post("/ai", json={"provider": "gemini", "action": "rewrite", "text": "hello world"})
    assert res.status_code == 401


def test_ai_gemini_mocked(client: TestClient):
    with patch("app.ai_provider._call_gemini", new=AsyncMock(return_value="Polished text.")) as mock_gem:
        res = client.post(
            "/ai",
            headers={"X-AI-Key": "AIzaFakeKey123"},
            json={"provider": "gemini", "action": "rewrite", "text": "raw text", "options": {"tone": "formal"}},
        )
        assert res.status_code == 200
        assert res.json() == {"result": "Polished text."}
        mock_gem.assert_awaited_once()


def _make_sample_pdf_bytes(texts: list[str], metadata: dict | None = None) -> bytes:
    import fitz

    doc = fitz.open()
    for t in texts:
        page = doc.new_page()
        page.insert_text((72, 72), t, fontsize=12)
    if metadata:
        doc.set_metadata(metadata)
    out = doc.tobytes()
    doc.close()
    return out


def test_analyze_xray_and_pii_detection(client: TestClient):
    pdf_bytes = _make_sample_pdf_bytes(
        ["Contact alice@example.com or 555-123-4567 for details."],
        metadata={"author": "Secret Author"},
    )
    res = client.post("/analyze", files={"file": ("report.pdf", pdf_bytes, "application/pdf")})
    assert res.status_code == 200
    xray = res.json()["xray"]
    assert xray["pages"] == 1
    assert xray["pii"]["emails"] >= 1
    assert xray["pii"]["phones"] >= 1
    assert xray["metadata"].get("author") == "Secret Author"


def test_pdf_split_rotate_watermark_and_numbers(client: TestClient):
    import fitz

    pdf_bytes = _make_sample_pdf_bytes(["Page One", "Page Two", "Page Three"])

    # Split range
    split_res = client.post(
        "/pdf/split",
        files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"pages": "1,3"},
    )
    assert split_res.status_code == 200
    dl = client.get(split_res.json()["result"]["download_url"])
    with fitz.open(stream=dl.content, filetype="pdf") as out_doc:
        assert len(out_doc) == 2

    # Rotate
    rot_res = client.post(
        "/pdf/rotate",
        files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"angle": "90", "pages": "1"},
    )
    assert rot_res.status_code == 200
    dl_rot = client.get(rot_res.json()["result"]["download_url"])
    with fitz.open(stream=dl_rot.content, filetype="pdf") as out_rot:
        assert out_rot[0].rotation == 90

    # Watermark & page numbers
    wm = client.post(
        "/pdf/watermark",
        files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"text": "DRAFT", "opacity": "0.25"},
    )
    assert wm.status_code == 200
    pn = client.post(
        "/pdf/page-numbers",
        files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"start_from": "1"},
    )
    assert pn.status_code == 200


@pytest.mark.parametrize(
    ("endpoint", "pages", "extra_data"),
    [
        ("/pdf/split", "abc", {}),
        ("/pdf/split", "1,,2", {}),
        ("/pdf/rotate", "abc", {"angle": "90"}),
        ("/pdf/rotate", "1,,2", {"angle": "90"}),
    ],
)
def test_pdf_page_spec_errors_are_actionable(
    client: TestClient,
    endpoint: str,
    pages: str,
    extra_data: dict[str, str],
):
    pdf_bytes = _make_sample_pdf_bytes(["Page One"])
    response = client.post(
        endpoint,
        files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"pages": pages, **extra_data},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Enter pages like 1-3, 5."


def test_pdf_protect_and_unlock(client: TestClient):
    import fitz

    pdf_bytes = _make_sample_pdf_bytes(["Top Secret Content"])
    prot = client.post(
        "/pdf/protect",
        files={"file": ("secret.pdf", pdf_bytes, "application/pdf")},
        data={"password": "mypassword"},
    )
    assert prot.status_code == 200
    enc_bytes = client.get(prot.json()["result"]["download_url"]).content

    with fitz.open(stream=enc_bytes, filetype="pdf") as enc_doc:
        assert enc_doc.needs_pass

    unlk = client.post(
        "/pdf/unlock",
        files={"file": ("secret_protected.pdf", enc_bytes, "application/pdf")},
        data={"password": "mypassword"},
    )
    assert unlk.status_code == 200
    dec_bytes = client.get(unlk.json()["result"]["download_url"]).content
    with fitz.open(stream=dec_bytes, filetype="pdf") as dec_doc:
        assert not dec_doc.needs_pass
        assert "Top Secret Content" in dec_doc[0].get_text("text")


def test_pdf_routes_return_standard_errors_for_protected_and_damaged_files(client: TestClient):
    protected = protect_pdf(_make_sample_pdf_bytes(["Protected content"]), "test-password")
    protected_response = client.post(
        "/pdf/watermark",
        files={"file": ("protected.pdf", protected, "application/pdf")},
    )
    assert protected_response.status_code == 400
    assert protected_response.json()["detail"] == PASSWORD_PROTECTED_PDF_MESSAGE

    damaged = b"%PDF-1.7\nnot a valid PDF"
    damaged_response = client.post(
        "/pdf/split",
        files={"file": ("damaged.pdf", damaged, "application/pdf")},
    )
    assert damaged_response.status_code == 400
    assert damaged_response.json()["detail"] == DAMAGED_PDF_MESSAGE

    analyze_damaged = client.post(
        "/analyze",
        files={"file": ("damaged.pdf", damaged, "application/pdf")},
    )
    assert analyze_damaged.status_code == 400
    assert analyze_damaged.json()["detail"] == DAMAGED_PDF_MESSAGE


def test_pdf_jobs_reject_password_protected_files_before_queueing(client: TestClient):
    protected = protect_pdf(_make_sample_pdf_bytes(["Protected content"]), "test-password")
    analyzed = client.post(
        "/analyze",
        files={"file": ("protected.pdf", protected, "application/pdf")},
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["xray"]["encrypted"] is True
    file_id = analyzed.json()["file_id"]

    converted = client.post("/convert", json={"file_id": file_id, "to": "txt"})
    assert converted.status_code == 400
    assert converted.json()["detail"] == PASSWORD_PROTECTED_PDF_MESSAGE

    compressed = client.post("/compress", json={"file_id": file_id})
    assert compressed.status_code == 400
    assert compressed.json()["detail"] == PASSWORD_PROTECTED_PDF_MESSAGE


def test_pdf_privacy_redactor(client: TestClient):
    import fitz

    pdf_bytes = _make_sample_pdf_bytes(
        ["Email me at john.doe@secret.org or call 9876543210. ConfidentialProject"],
        metadata={"author": "Hidden Name", "title": "Private Doc"},
    )
    res = client.post(
        "/pdf/redact-pii",
        files={"file": ("leak.pdf", pdf_bytes, "application/pdf")},
        data={"strip_metadata": "true", "custom_terms": "ConfidentialProject"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["stats"]["emails"] >= 1
    assert body["stats"]["phones"] >= 1
    assert body["stats"]["custom"] >= 1
    assert body["stats"]["metadata_stripped"] >= 1

    red_bytes = client.get(body["result"]["download_url"]).content
    with fitz.open(stream=red_bytes, filetype="pdf") as red_doc:
        text = red_doc[0].get_text("text")
        assert "john.doe@secret.org" not in text
        assert "ConfidentialProject" not in text
        assert not red_doc.metadata.get("author")


def test_pdf_privacy_redactor_removes_indian_identifiers(client: TestClient):
    examples = [
        "+91 98765 43210",
        "98765-43210",
        "1234 5678 9012",
        "1234.5678.9012",
        "ABCDE1234F",
    ]
    pdf_bytes = _make_sample_pdf_bytes(examples)
    res = client.post(
        "/pdf/redact-pii",
        files={"file": ("indian-identifiers.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    stats = res.json()["stats"]
    assert stats["phones"] == 2
    assert stats["cards_or_ids"] == 3

    red_bytes = client.get(res.json()["result"]["download_url"]).content
    with fitz.open(stream=red_bytes, filetype="pdf") as red_doc:
        text = "\n".join(page.get_text("text") for page in red_doc)
    assert all(example not in text for example in examples)


def test_undefined_cp1252_byte_returns_friendly_text_errors(client: TestClient):
    data = b"a" * 5000 + b"\x81"
    analyzed = client.post(
        "/analyze",
        files={"file": ("legacy.txt", data, "text/plain")},
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["type"] == "txt"
    file_id = analyzed.json()["file_id"]

    text_response = client.get(f"/files/{file_id}/text")
    assert text_response.status_code == 400
    assert text_response.json()["detail"] == (
        "Text file bytes could not be decoded as UTF-8, UTF-16, or Windows-1252."
    )

    started = client.post("/convert", json={"file_id": file_id, "to": "html"})
    assert started.status_code == 200
    job_id = started.json()["job_id"]
    for _ in range(200):
        response = client.get(f"/jobs/{job_id}")
        assert response.status_code == 200
        job = response.json()
        if job["status"] in {"done", "failed"}:
            break
        time.sleep(0.05)
    else:
        raise AssertionError("Job timed out after 10 seconds")
    assert job["status"] == "failed"
    assert job["error"] == text_response.json()["detail"]


def test_pdf_privacy_redactor_refuses_image_only_scans(client: TestClient):
    image = BytesIO()
    Image.new("RGB", (300, 400), "white").save(image, format="PNG")
    with fitz.open() as source:
        page = source.new_page(width=300, height=400)
        page.insert_image(page.rect, stream=image.getvalue())
        scanned_pdf = source.tobytes()

    res = client.post(
        "/pdf/redact-pii",
        files={"file": ("scan.pdf", scanned_pdf, "application/pdf")},
    )
    assert res.status_code == 400
    assert "could not be OCR-checked" in res.json()["detail"]
    assert "Explicitly confirm" in res.json()["detail"]


def test_pdf_privacy_redactor_requires_consent_if_image_ocr_fails(
    client: TestClient,
    monkeypatch,
):
    image = BytesIO()
    Image.new("RGB", (300, 400), "white").save(image, format="PNG")
    with fitz.open() as source:
        page = source.new_page(width=300, height=400)
        page.insert_text((20, 30), "Selectable text with user@example.com")
        page.insert_image(fitz.Rect(20, 60, 280, 380), stream=image.getvalue())
        mixed_pdf = source.tobytes()

    def unavailable_ocr(_page, **_kwargs):
        raise RuntimeError("Tesseract is unavailable")

    monkeypatch.setattr(fitz.Page, "get_textpage_ocr", unavailable_ocr)
    refused = client.post(
        "/pdf/redact-pii",
        files={"file": ("mixed-page.pdf", mixed_pdf, "application/pdf")},
    )
    assert refused.status_code == 400
    assert "Explicitly confirm" in refused.json()["detail"]

    continued = client.post(
        "/pdf/redact-pii",
        files={"file": ("mixed-page.pdf", mixed_pdf, "application/pdf")},
        data={"allow_unchecked_images": "true"},
    )
    assert continued.status_code == 200
    assert continued.json()["stats"]["images_unchecked"] == 1
    assert "Image text may have been missed" in continued.json()["result"]["warning"]
    assert "Check every page" in continued.json()["result"]["warning"]


def test_redaction_endpoint_offloads_processing_from_event_loop(monkeypatch):
    worker_threads = []
    stats = {
        "emails": 0,
        "phones": 0,
        "cards_or_ids": 0,
        "custom": 0,
        "metadata_stripped": 0,
        "images_unchecked": 0,
        "image_pages": 0,
    }

    async def fake_read_pdf_upload(_file):
        return b"pdf", "sample"

    def fake_redact(*_args, **_kwargs):
        worker_threads.append(threading.get_ident())
        return b"redacted pdf", stats

    monkeypatch.setattr(main_module, "_read_pdf_upload", fake_read_pdf_upload)
    monkeypatch.setattr(main_module, "redact_pii_pdf", fake_redact)
    monkeypatch.setattr(
        main_module,
        "_store_ready_result",
        lambda _data, _name, extra: {"result": {}, "stats": extra},
    )

    async def run_endpoint():
        event_loop_thread = threading.get_ident()
        await main_module.api_redact_pii(
            file=None,
            strip_metadata=True,
            custom_terms="",
            allow_unchecked_images=False,
        )
        return event_loop_thread

    event_loop_thread = asyncio.run(run_endpoint())

    assert len(worker_threads) == 1
    assert worker_threads[0] != event_loop_thread


def test_redaction_api_rejects_pdfs_above_page_limit(client: TestClient):
    with fitz.open() as pdf:
        for _ in range(26):
            pdf.new_page()
        source = pdf.tobytes()

    response = client.post(
        "/pdf/redact-pii",
        files={"file": ("large-report.pdf", source, "application/pdf")},
    )

    assert response.status_code == 400
    assert "up to 25 pages" in response.json()["detail"]


def test_redaction_api_accepts_pdfs_at_page_limit(client: TestClient):
    with fitz.open() as pdf:
        for _ in range(25):
            pdf.new_page()
        source = pdf.tobytes()

    response = client.post(
        "/pdf/redact-pii",
        files={"file": ("report.pdf", source, "application/pdf")},
    )

    assert response.status_code == 200


def test_pdf_privacy_redactor_ocr_redacts_matches_in_images(client: TestClient, monkeypatch):
    image = BytesIO()
    Image.new("RGB", (300, 200), "white").save(image, format="PNG")
    with fitz.open() as scanned:
        page = scanned.new_page(width=300, height=200)
        page.insert_image(page.rect, stream=image.getvalue())
        scanned_pdf = scanned.tobytes()

    def fake_ocr(page, **_kwargs):
        page.insert_text((30, 70), "user@example.com", fontsize=16)
        return page.get_textpage()

    monkeypatch.setattr(fitz.Page, "get_textpage_ocr", fake_ocr)
    redacted_pdf, stats = redact_pii_pdf(scanned_pdf)

    assert stats["emails"] == 1
    assert stats["images_unchecked"] == 0
    with fitz.open(stream=redacted_pdf, filetype="pdf") as redacted:
        page = redacted[0]
        rendered = page.get_pixmap()
        image_result = Image.frombytes("RGB", (rendered.width, rendered.height), rendered.samples)
        assert min(image_result.getpixel((40, 60))) < 80

    response = client.post(
        "/pdf/redact-pii",
        files={"file": ("image.pdf", scanned_pdf, "application/pdf")},
    )
    assert response.status_code == 200
    warning = response.json()["result"]["warning"]
    assert "Image text may have been missed" in warning
    assert "Check every page" in warning


def test_pdf_privacy_redactor_counts_native_and_ocr_match_once(monkeypatch):
    image = BytesIO()
    Image.new("RGB", (300, 200), "white").save(image, format="PNG")
    with fitz.open() as source:
        page = source.new_page(width=300, height=200)
        page.insert_text((30, 70), "user@example.com", fontsize=16)
        page.insert_image(fitz.Rect(0, 100, 300, 200), stream=image.getvalue())
        pdf_bytes = source.tobytes()

    original_search = fitz.Page.search_for

    def fake_ocr(page, **_kwargs):
        return page.get_textpage()

    def slightly_shifted_ocr_search(page, text, *, textpage=None, **kwargs):
        rectangles = original_search(page, text, textpage=textpage, **kwargs)
        if textpage is not None:
            return [fitz.Rect(rect.x0 + 0.5, rect.y0, rect.x1 + 0.5, rect.y1) for rect in rectangles]
        return rectangles

    monkeypatch.setattr(fitz.Page, "get_textpage_ocr", fake_ocr)
    monkeypatch.setattr(fitz.Page, "search_for", slightly_shifted_ocr_search)
    _, stats = redact_pii_pdf(pdf_bytes)

    assert stats["emails"] == 1


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is installed in the production Docker image")
@pytest.mark.parametrize("scan_style", ["tilted", "faint"])
def test_redaction_ocr_warns_for_mixed_tilted_and_faint_scans(client: TestClient, scan_style: str):
    image = Image.new("RGB", (2400, 800), "white")
    draw = ImageDraw.Draw(image)
    color = (125, 125, 125) if scan_style == "faint" else "black"
    draw.text((120, 300), "scan@example.com", fill=color, font=ImageFont.load_default(size=96))
    if scan_style == "tilted":
        image = image.rotate(-6, resample=Image.Resampling.BICUBIC, fillcolor="white")
    encoded = BytesIO()
    image.save(encoded, format="PNG")

    with fitz.open() as scanned:
        page = scanned.new_page(width=2400, height=800)
        page.insert_image(page.rect, stream=encoded.getvalue())
        page.insert_text((60, 70), "Typed contact: typed@example.com", fontsize=24)
        scanned_pdf = scanned.tobytes()

    response = client.post(
        "/pdf/redact-pii",
        files={"file": (f"{scan_style}-mixed.pdf", scanned_pdf, "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["stats"]["emails"] == 2
    warning = response.json()["result"]["warning"]
    assert "Image text may have been missed" in warning
    assert "Check every page" in warning


def test_compare_documents_and_images_to_pdf(client: TestClient):
    pdf_a = _make_sample_pdf_bytes(["Line 1\nLine 2\nLine 3"])
    pdf_b = _make_sample_pdf_bytes(["Line 1\nLine 2 updated\nLine 3\nLine 4"])
    cmp_res = client.post(
        "/pdf/compare",
        files={
            "file_a": ("a.pdf", pdf_a, "application/pdf"),
            "file_b": ("b.pdf", pdf_b, "application/pdf"),
        },
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["added_lines"] >= 1
    assert cmp_data["removed_lines"] >= 1
    assert 0 < cmp_data["similarity_pct"] < 100

    png = _make_png_bytes(100, 100)
    img_res = client.post(
        "/images-to-pdf",
        files=[("files", ("p1.png", png, "image/png")), ("files", ("p2.png", png, "image/png"))],
    )
    assert img_res.status_code == 200
    assert img_res.json()["result"]["name"] == "images_bundle.pdf"


def test_export_document_to_pdf_and_docx(client: TestClient):
    res_pdf = client.post("/export", json={"name": "spec", "content": "# Title\n\nBody text.", "format": "pdf"})
    assert res_pdf.status_code == 200
    assert res_pdf.json()["name"] == "spec.pdf"

    res_docx = client.post("/export", json={"name": "spec", "content": "# Title\n\nBody text.", "format": "docx"})
    assert res_docx.status_code == 200
    assert res_docx.json()["name"] == "spec.docx"


@pytest.mark.parametrize(
    "filename",
    ["../../outside/report.txt", r"..\..\outside\report.txt"],
)
def test_analyze_stores_upload_using_safe_basename(client: TestClient, filename: str):
    response = client.post(
        "/analyze",
        files={"file": (filename, b"Plain text upload.", "text/plain")},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "report.txt"
    stored = job_manager.get_file(response.json()["file_id"])
    assert stored is not None
    assert stored.name == "report.txt"
    assert Path(stored.path).resolve().parent == Path(settings.storage_dir).resolve()


def test_store_ready_result_uses_safe_basename():
    result = main_module._store_ready_result(b"result", "../../outside/result.txt")

    assert result["result"]["name"] == "result.txt"
    job = job_manager.jobs[result["job_id"]]
    assert Path(job.result_path).resolve().parent == Path(settings.storage_dir).resolve()


def test_export_uses_safe_basename_for_output_name(client: TestClient):
    response = client.post(
        "/export",
        json={"name": "../../outside/export.txt", "content": "safe content", "format": "txt"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "export.txt"
    job_id = response.json()["download_url"].rsplit("/", 1)[-1]
    job = job_manager.jobs[job_id]
    assert Path(job.result_path).resolve().parent == Path(settings.storage_dir).resolve()


def test_analyze_reads_at_most_one_byte_past_upload_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_file_size_bytes", 8)

    class OversizedUpload:
        filename = "oversized.txt"

        def __init__(self):
            self.read_sizes = []

        async def read(self, size=-1):
            self.read_sizes.append(size)
            return b"x" * (10 if size == -1 else size)

    upload = OversizedUpload()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main_module.analyze_file(upload))

    assert exc.value.status_code == 413
    assert upload.read_sizes == [9]


def test_document_compare_enforces_each_upload_limit(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "max_file_size_bytes", 8)
    response = client.post(
        "/pdf/compare",
        files={
            "file_a": ("large.txt", b"x" * 9, "text/plain"),
            "file_b": ("small.txt", b"ok", "text/plain"),
        },
    )

    assert response.status_code == 413
