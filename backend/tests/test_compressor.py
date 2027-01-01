from io import BytesIO

import fitz
import numpy as np
from PIL import Image

from app.compressor import compress_file


def _noisy_png(width=640, height=640):
    pixels = np.random.default_rng(42).integers(0, 256, (height, width, 3), dtype=np.uint8)
    image = Image.fromarray(pixels, "RGB")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_png_compression_levels_never_grow_and_can_meet_target():
    source = _noisy_png()
    for level in ("low", "medium", "high"):
        compressed = compress_file(source, "png", level=level)
        assert len(compressed) <= len(source)

    targeted = compress_file(source, "png", target_kb=100)
    assert len(targeted) <= 100 * 1024
    with Image.open(BytesIO(targeted)) as image:
        image.verify()
    assert compress_file(source, "png", target_kb=2_000) == source


def test_pdf_compression_reencodes_embedded_images_without_growing():
    image = _noisy_png(900, 900)
    with fitz.open() as source:
        page = source.new_page(width=600, height=800)
        page.insert_image(page.rect, stream=image)
        raw_pdf = source.tobytes()

    for level in ("low", "medium", "high"):
        compressed = compress_file(raw_pdf, "pdf", level=level)
        assert len(compressed) < len(raw_pdf)
        with fitz.open(stream=compressed, filetype="pdf") as result:
            assert len(result) == 1
            assert result[0].get_images()


def test_png_compression_preserves_transparency():
    image = Image.new("RGBA", (256, 256), (255, 0, 0, 0))
    image.paste((0, 0, 255, 255), (80, 80, 180, 180))
    source = BytesIO()
    image.save(source, format="PNG")

    compressed = compress_file(source.getvalue(), "png", level="high")
    with Image.open(BytesIO(compressed)) as result:
        assert result.mode in ("P", "RGBA")
        assert result.convert("RGBA").getpixel((10, 10))[3] == 0
        assert result.convert("RGBA").getpixel((100, 100))[3] >= 250


def test_image_compression_applies_exif_orientation():
    pixels = np.random.default_rng(7).integers(0, 256, (400, 600, 3), dtype=np.uint8)
    image = Image.fromarray(pixels, "RGB")
    exif = Image.Exif()
    exif[274] = 6
    source = BytesIO()
    image.save(source, format="JPEG", quality=95, exif=exif)

    compressed = compress_file(source.getvalue(), "jpg", level="high")
    with Image.open(BytesIO(compressed)) as result:
        assert result.width < result.height


def test_animated_webp_compression_keeps_all_frames():
    rng = np.random.default_rng(8)
    frames = [
        Image.fromarray(rng.integers(0, 256, (300, 300, 3), dtype=np.uint8), "RGB")
        for _ in range(2)
    ]
    source = BytesIO()
    frames[0].save(
        source,
        format="WEBP",
        save_all=True,
        append_images=frames[1:],
        duration=[100, 200],
        loop=0,
        quality=95,
    )

    compressed = compress_file(source.getvalue(), "webp", level="high")
    assert len(compressed) < len(source.getvalue())
    with Image.open(BytesIO(compressed)) as result:
        assert result.n_frames == 2
