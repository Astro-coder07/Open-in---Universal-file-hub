from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image


@lru_cache(maxsize=1)
def model_session():
    model = Path(__file__).resolve().parents[2] / "models" / "u2netp.onnx"
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])


def remove_background(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as original:
        if original.width * original.height > 40000000:
            raise ValueError("Choose an image under 40 megapixels for AI background removal.")
        original.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
        image = original.convert("RGBA")
    sample = np.asarray(image.convert("RGB").resize((320, 320), Image.Resampling.LANCZOS), dtype=np.float32)
    sample /= max(float(sample.max()), 1.0)
    sample = (sample - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([0.229, 0.224, 0.225], dtype=np.float32)
    tensor = np.transpose(sample, (2, 0, 1))[None, ...]
    session = model_session()
    prediction = session.run(None, {session.get_inputs()[0].name: tensor})[0][0, 0]
    low, high = float(prediction.min()), float(prediction.max())
    mask = np.clip((prediction - low) / max(high - low, 1e-8) * 255, 0, 255).astype(np.uint8)
    alpha = Image.fromarray(mask).resize(image.size, Image.Resampling.LANCZOS)
    existing = np.asarray(image.getchannel("A"), dtype=np.uint16)
    matte = (np.asarray(alpha, dtype=np.uint16) * existing // 255).astype(np.uint8)
    image.putalpha(Image.fromarray(matte))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
