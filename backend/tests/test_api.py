import asyncio
from io import BytesIO
from unittest.mock import AsyncMock, patch
import time
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app import main as main_module
from app.config import settings
from app.jobs import job_manager
from app.main import app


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
