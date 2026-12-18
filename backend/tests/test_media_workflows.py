from io import BytesIO
from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image
import numpy as np

from app.main import app
from app.media_workflows import arrange_pdf, pdf_previews, render_pdf_page


def test_pdf_preview_and_arrange():
    with fitz.open() as doc:
        doc.new_page().insert_text((50, 50), "First")
        doc.new_page().insert_text((50, 50), "Second")
        data = doc.tobytes()
    assert len(pdf_previews(data)) == 2
    result = arrange_pdf(data, '[{"index":1,"rotation":90},{"index":0}]')
    with fitz.open(stream=result, filetype="pdf") as doc:
        assert "Second" in doc[0].get_text()
        assert doc[0].rotation == 90
        assert "First" in doc[1].get_text()


def test_pdf_view_page(tmp_path):
    path = tmp_path / "sample.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((50, 50), "Viewer")
        doc.save(path)
    image, count = render_pdf_page(str(path), 1)
    assert image.startswith(b"\x89PNG")
    assert count == 1
    with pytest.raises(ValueError):
        render_pdf_page(str(path), 2)


def test_arrange_rejects_empty_or_invalid_pages():
    with fitz.open() as doc:
        doc.new_page()
        data = doc.tobytes()
    for order in ("[]", '[{"index":3}]', '[{"index":0,"rotation":45}]'):
        with pytest.raises(ValueError):
            arrange_pdf(data, order)


def test_background_endpoint_returns_png():
    buf = BytesIO()
    Image.new("RGB", (12, 12), "white").save(buf, format="PNG")
    data = buf.getvalue()
    with patch("app.background.remove_background", return_value=data) as remove:
        with TestClient(app) as client:
            response = client.post("/media/background", files={"file": ("sample.png", data, "image/png")})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == data
    remove.assert_called_once_with(data)


def test_background_limits_output_dimensions():
    from app.background import remove_background

    class Session:
        def get_inputs(self):
            return [type("Input", (), {"name": "image"})()]

        def run(self, _outputs, _inputs):
            return [np.ones((1, 1, 320, 320), dtype=np.float32)]

    buf = BytesIO()
    Image.new("RGB", (3000, 100), "white").save(buf, format="PNG")
    with patch("app.background.model_session", return_value=Session()):
        result = remove_background(buf.getvalue())
    with Image.open(BytesIO(result)) as image:
        assert image.width <= 2048
        assert image.height <= 2048
        assert image.mode == "RGBA"


def test_ocr_endpoint_returns_text():
    with patch("app.media_workflows.ocr_markdown", return_value="Sample text"):
        with TestClient(app) as client:
            response = client.post("/media/ocr", files={"file": ("sample.png", b"sample", "image/png")})
    assert response.status_code == 200
    assert response.json()["markdown"] == "Sample text"
